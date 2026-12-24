// Sarsıntı bulanıklığı giderme: ham rgb24 kareleri stdin'den okur, NAFNet'ten geçirip stdout'a yazar.
//   netlestir <genişlik> <yükseklik>      derlenmiş model programın yanındaki NAFNet_REDS.mlmodelc'dir
//   netlestir --derle <model.mlpackage>   modeli bir kez derleyip programın yanına koyar
import CoreML
import CoreVideo
import Foundation

let KARO = 384, PAY = 64   // model sabit 384×384 işler; karolar 64 piksel üst üste biner ve yumuşak birleşir

func bitir(_ m: String) -> Never { FileHandle.standardError.write((m + "\n").data(using: .utf8)!); exit(1) }

let klasor = URL(fileURLWithPath: CommandLine.arguments[0]).resolvingSymlinksInPath().deletingLastPathComponent()
let model = klasor.appendingPathComponent("NAFNet_REDS.mlmodelc")
let arg = CommandLine.arguments

func yerler(_ n: Int) -> [Int] { n <= KARO ? [0] : Array(stride(from: 0, to: n - KARO, by: KARO - PAY)) + [n - KARO] }

func agirliklar(_ bas: Int, _ n: Int) -> [Float] {
  (0..<KARO).map { i in
    var w: Float = 1
    if bas > 0 { w = min(w, Float(i + 1) / Float(PAY)) }
    if bas + KARO < n { w = min(w, Float(KARO - i) / Float(PAY)) }
    return w
  }
}

do {
  if arg.count == 3, arg[1] == "--derle" {
    let gecici = try MLModel.compileModel(at: URL(fileURLWithPath: arg[2]))
    try? FileManager.default.removeItem(at: model)
    try FileManager.default.moveItem(at: gecici, to: model)
    exit(0)
  }
  guard arg.count == 3, let W = Int(arg[1]), let H = Int(arg[2]), W > 0, H > 0, W <= 8192, H <= 8192 else { bitir("Geçersiz boyut") }
  let ayar = MLModelConfiguration()
  ayar.computeUnits = .cpuAndNeuralEngine   // M2'de GPU'dan 3 kat hızlı; GPU Real-ESRGAN'a kalır
  let ag = try MLModel(contentsOf: model, configuration: ayar)
  var tampon: CVPixelBuffer?
  CVPixelBufferCreate(nil, KARO, KARO, kCVPixelFormatType_32BGRA, [kCVPixelBufferIOSurfacePropertiesKey: [:]] as CFDictionary, &tampon)
  guard let pb = tampon else { bitir("Bellek yetmedi") }
  let xs = yerler(W).map { ($0, agirliklar($0, W)) }, ys = yerler(H).map { ($0, agirliklar($0, H)) }
  let boy = W * H * 3
  var kare = [UInt8](repeating: 0, count: boy), top = [Float](repeating: 0, count: boy), pay = [Float](repeating: 0, count: W * H)

  while true {
    let okunan = fread(&kare, 1, boy, stdin)
    if okunan == 0 { break }
    if okunan < boy { bitir("Yarım kare geldi") }
    for i in 0..<boy { top[i] = 0 }
    for i in 0..<(W * H) { pay[i] = 0 }
    for (y0, wy) in ys { for (x0, wx) in xs {
      try autoreleasepool {
        CVPixelBufferLockBaseAddress(pb, [])
        let p = CVPixelBufferGetBaseAddress(pb)!.assumingMemoryBound(to: UInt8.self), s = CVPixelBufferGetBytesPerRow(pb)
        for y in 0..<KARO {
          let satir = min(y0 + y, H - 1) * W   // karodan küçük videoda kenar pikseli uzatılır
          for x in 0..<KARO {
            let i = (satir + min(x0 + x, W - 1)) * 3, j = y * s + x * 4
            p[j] = kare[i + 2]; p[j + 1] = kare[i + 1]; p[j + 2] = kare[i]; p[j + 3] = 255
          }
        }
        CVPixelBufferUnlockBaseAddress(pb, [])
        let sonuc = try ag.prediction(from: MLDictionaryFeatureProvider(dictionary: ["input": MLFeatureValue(pixelBuffer: pb)]))
        guard let o = sonuc.featureValue(for: "output")?.imageBufferValue, CVPixelBufferGetPixelFormatType(o) == kCVPixelFormatType_32BGRA else { bitir("Model beklenen çıktıyı vermedi") }
        CVPixelBufferLockBaseAddress(o, .readOnly)
        let q = CVPixelBufferGetBaseAddress(o)!.assumingMemoryBound(to: UInt8.self), t = CVPixelBufferGetBytesPerRow(o)
        for y in 0..<min(KARO, H) { for x in 0..<min(KARO, W) {
          let w = wx[x] * wy[y], i = (y0 + y) * W + x0 + x, j = y * t + x * 4
          pay[i] += w
          top[i * 3] += w * Float(q[j + 2]); top[i * 3 + 1] += w * Float(q[j + 1]); top[i * 3 + 2] += w * Float(q[j])
        } }
        CVPixelBufferUnlockBaseAddress(o, .readOnly)
      }
    } }
    for i in 0..<(W * H) { for k in 0..<3 { kare[i * 3 + k] = UInt8(max(0, min(255, (top[i * 3 + k] / pay[i]).rounded()))) } }
    if fwrite(&kare, 1, boy, stdout) < boy { exit(1) }
    fflush(stdout)
  }
} catch { bitir("NAFNet çalışmadı: \(error.localizedDescription)") }

// Apple Vision text lines of one image (AGENTS r140 print-direction check).
// usage: vision_text <image>  ->  JSON [{text, confidence, angle_deg, box}] in image pixels, y down.
// angle_deg is the reading direction of the line: 0 reads left to right, ±90 reads down or up the frame.
import Foundation
import Vision
import CoreImage

let url = URL(fileURLWithPath: CommandLine.arguments[1])
guard let image = CIImage(contentsOf: url) else { FileHandle.standardError.write("unreadable image\n".data(using: .utf8)!); exit(2) }
let width = Double(image.extent.width), height = Double(image.extent.height)
let request = VNRecognizeTextRequest()
request.recognitionLevel = .accurate
request.usesLanguageCorrection = false
do { try VNImageRequestHandler(ciImage: image, orientation: .up, options: [:]).perform([request]) }
catch { FileHandle.standardError.write("vision failed\n".data(using: .utf8)!); exit(3) }
var lines: [[String: Any]] = []
for observation in request.results ?? [] {
    guard let candidate = observation.topCandidates(1).first else { continue }
    // Vision is normalized with the origin bottom-left; convert to pixels with y down.
    func pixel(_ p: CGPoint) -> (Double, Double) { (Double(p.x) * width, (1 - Double(p.y)) * height) }
    let tl = pixel(observation.topLeft), tr = pixel(observation.topRight)
    let bl = pixel(observation.bottomLeft), br = pixel(observation.bottomRight)
    let angle = atan2(tr.1 - tl.1, tr.0 - tl.0) * 180 / Double.pi
    let xs = [tl.0, tr.0, bl.0, br.0], ys = [tl.1, tr.1, bl.1, br.1]
    lines.append(["text": candidate.string, "confidence": Double(candidate.confidence),
                  "angle_deg": (angle * 10).rounded() / 10,
                  "box": [xs.min()!, ys.min()!, xs.max()!, ys.max()!].map { $0.rounded() }])
}
print(String(data: try! JSONSerialization.data(withJSONObject: lines, options: [.sortedKeys]), encoding: .utf8)!)

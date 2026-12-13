import Foundation
import Vision
import AppKit
import PDFKit
import ImageIO

func lines(_ image: CGImage) throws -> [String] {
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.recognitionLanguages = ["ko-KR", "en-US"]
    request.usesLanguageCorrection = true
    try VNImageRequestHandler(cgImage: image, options: [:]).perform([request])
    return (request.results ?? []).compactMap {
        guard let result = $0.topCandidates(1).first, result.confidence >= 0.45 else { return nil }
        return result.string
    }
}

func decode(_ image: NSImage) -> CGImage? {
    image.cgImage(forProposedRect: nil, context: nil, hints: nil)
}

do {
    let url = URL(fileURLWithPath: CommandLine.arguments[1])
    var pages: [[String: Any]] = []
    if url.pathExtension.lowercased() == "pdf" {
        guard let doc = PDFDocument(url: url), !doc.isLocked, doc.pageCount > 0, doc.pageCount <= 20 else {
            throw NSError(domain: "Unsupported PDF", code: 1)
        }
        for i in 0..<doc.pageCount {
            guard let page = doc.page(at: i) else { continue }
            let text = page.string?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
            if !text.isEmpty {
                pages.append(["location": "page \(i + 1)", "kind": "text", "text": text])
            } else if let image = decode(page.thumbnail(of: NSSize(width: 1400, height: 1800), for: .mediaBox)) {
                pages.append(["location": "page \(i + 1)", "kind": "ocr", "text": try lines(image).joined(separator: "\n")])
            }
        }
    } else {
        guard let imageSource = CGImageSourceCreateWithURL(url as CFURL, nil),
              let image = CGImageSourceCreateThumbnailAtIndex(imageSource, 0, [
                kCGImageSourceCreateThumbnailFromImageAlways: true,
                kCGImageSourceThumbnailMaxPixelSize: 2400,
                kCGImageSourceCreateThumbnailWithTransform: true
              ] as CFDictionary) else {
            throw NSError(domain: "Unsupported image", code: 2)
        }
        pages.append(["location": "image", "kind": "ocr", "text": try lines(image).joined(separator: "\n")])
    }
    FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject: pages))
} catch {
    FileHandle.standardError.write(Data("문서 또는 이미지의 텍스트를 읽을 수 없습니다.\n".utf8))
    exit(1)
}

// Apple SpeechTranscriber as a service. stdin: int32 sample count, then that many float32 (16 kHz mono).
// stdout: one JSON line per window, [[start, end, word, confidence], ...], times in the window.
import AVFoundation
import Foundation
import Speech

enum Cell: Encodable {
  case n(Double), s(String)
  func encode(to e: Encoder) throws {
    var c = e.singleValueContainer()
    switch self { case .n(let v): try c.encode(v); case .s(let v): try c.encode(v) }
  }
}

func read(_ count: Int) -> Data? {
  var data = Data()
  while data.count < count {
    guard let part = try? FileHandle.standardInput.read(upToCount: count - data.count), !part.isEmpty else { return nil }
    data.append(part)
  }
  return data
}

func transcriber() -> SpeechTranscriber {
  SpeechTranscriber(locale: Locale(identifier: "en_US"), transcriptionOptions: [], reportingOptions: [],
                    attributeOptions: [.audioTimeRange, .transcriptionConfidence])
}

@main struct Main {
  static func main() async throws {
    if let request = try await AssetInventory.assetInstallationRequest(supporting: [transcriber()]) {
      try await request.downloadAndInstall()
    }
    guard let target = await SpeechAnalyzer.bestAvailableAudioFormat(compatibleWith: [transcriber()]) else { exit(2) }
    let source = AVAudioFormat(commonFormat: .pcmFormatFloat32, sampleRate: 16000, channels: 1, interleaved: false)!
    while let header = read(4) {
      let count = Int(header.withUnsafeBytes { $0.load(as: Int32.self) })
      guard let samples = read(count * 4) else { break }
      let buffer = AVAudioPCMBuffer(pcmFormat: source, frameCapacity: AVAudioFrameCount(count))!
      buffer.frameLength = AVAudioFrameCount(count)
      _ = samples.withUnsafeBytes { memcpy(buffer.floatChannelData![0], $0.baseAddress!, count * 4) }
      let out = AVAudioPCMBuffer(pcmFormat: target, frameCapacity: AVAudioFrameCount(Double(count) * target.sampleRate / 16000) + 64)!
      var given = false
      var error: NSError?
      AVAudioConverter(from: source, to: target)!.convert(to: out, error: &error) { _, status in
        if given { status.pointee = .endOfStream; return nil }
        given = true; status.pointee = .haveData; return buffer
      }
      let module = transcriber()
      let analyzer = SpeechAnalyzer(modules: [module])
      let results = Task { () -> [[Cell]] in
        var words: [[Cell]] = []
        for try await result in module.results {
          for run in result.text.runs {
            guard let range = run.audioTimeRange else { continue }
            let text = String(result.text[run.range].characters).trimmingCharacters(in: .whitespaces)
            if text.isEmpty { continue }
            words.append([.n(range.start.seconds), .n(range.end.seconds), .s(text), .n(run.transcriptionConfidence ?? 0)])
          }
        }
        return words
      }
      let (inputs, feed) = AsyncStream<AnalyzerInput>.makeStream()
      feed.yield(AnalyzerInput(buffer: out))
      feed.finish()
      if let last = try await analyzer.analyzeSequence(inputs) { try await analyzer.finalizeAndFinish(through: last) }
      else { await analyzer.cancelAndFinishNow() }
      var line = try JSONEncoder().encode(try await results.value)
      line.append(10)
      FileHandle.standardOutput.write(line)
    }
  }
}

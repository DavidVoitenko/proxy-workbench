import Darwin
import Foundation
#if canImport(FoundationModels)
import FoundationModels
#endif

private let helperSchema = "proxy-workbench/local-explanation-helper"
private let helperSchemaVersion = 1
private let defaultTimeoutSeconds: Double = 15.0
private let minTimeoutSeconds: Double = 1.0
private let maxTimeoutSeconds: Double = 60.0
private let maxInputBytes = 4096
private let maxFieldChars = 400

private let allowedLanguages: Set<String> = ["ru", "en"]
private let serviceRefusalCodes: Set<String> = [
    "HTTP_403", "HTTP_429", "RATE_LIMITED", "VERIFICATION_REQUIRED", "HTTP_401", "HTTP_4XX",
]
private let serviceRefusalCategories: Set<String> = ["blocked", "rate_limit"]

private let allowedCodeCategories: [String: Set<String>] = [
    "AUTH_FAILED": ["proxy_auth", "handshake"],
    "HTTP_407": ["proxy_auth"],
    "E_SECRET_UPSTREAM_AUTH_FAILED": ["proxy_auth"],
    "E_SECRET_UPSTREAM_AUTH_REQUIRED": ["proxy_auth"],
    "E_SECRET_NOT_PROVIDED": ["proxy_auth"],
    "E_SECRET_VAULT_LOCKED": ["proxy_auth"],
    "PROXY_REJECTED": ["proxy_rejected"],
    "HTTP_429": ["rate_limit", "blocked"],
    "RATE_LIMITED": ["rate_limit", "blocked"],
    "HTTP_502": ["target_unavailable", "proxy_rejected", "http_status"],
    "HTTP_503": ["target_unavailable", "proxy_rejected", "http_status"],
    "HTTP_504": ["target_unavailable", "proxy_rejected", "http_status"],
    "HTTP_5XX": ["target_unavailable", "proxy_rejected", "http_status"],
    "TARGET_UNAVAILABLE": ["target_unavailable"],
    "TARGET_OUTAGE": ["target_unavailable"],
    "HTTP_403": ["blocked", "http_status"],
    "VERIFICATION_REQUIRED": ["blocked"],
    "HTTP_3XX": ["http_status"],
    "HTTP_400": ["http_status"],
    "HTTP_401": ["http_status", "blocked"],
    "HTTP_404": ["http_status"],
    "HTTP_4XX": ["http_status", "blocked"],
    "HTTP_500": ["http_status"],
    "CONTENT_MISMATCH": ["format"],
    "HASH_MISMATCH": ["format"],
    "CONTENT_TYPE": ["format"],
    "JSON_ASSERT": ["format"],
    "REDIRECT_LOOP": ["format"],
    "REDIRECT_TOO_MANY": ["format"],
    "BODY_TOO_SMALL": ["size_rule", "format"],
    "BODY_TOO_LARGE": ["size_rule", "budget"],
    "E_TARGET_LATENCY_EXCEEDED": ["latency"],
    "E_STATE_LATENCY": ["latency"],
    "BUDGET_EXHAUSTED": ["budget"],
    "E_LIMIT_BUDGET": ["budget"],
    "CONTENT_TRUNCATED": ["incomplete"],
    "CONNECTION_SHORT": ["incomplete"],
    "CONNECTION_CLOSED": ["incomplete"],
    "INSUFFICIENT_SAMPLE": ["incomplete"],
    "DEVICE_NETWORK_DOWN": ["device_network"],
    "LOCAL_NETWORK_UNAVAILABLE": ["device_network"],
    "DNS_ERROR": ["dns"],
    "DNS_TIMEOUT": ["dns"],
    "DEVICE_DNS_FAILURE": ["dns"],
    "UNREACHABLE": ["tcp"],
    "TCP_TIMEOUT": ["tcp"],
    "CONNECT_TIMEOUT": ["tcp"],
    "TCP_REFUSED": ["tcp"],
    "TCP_RESET": ["tcp"],
    "E_PROBE_CONNECT": ["tcp"],
    "HANDSHAKE_ERROR": ["handshake", "proxy_rejected"],
    "HANDSHAKE_TIMEOUT": ["handshake", "proxy_rejected"],
    "HANDSHAKE_PROTOCOL": ["handshake", "proxy_rejected"],
    "PROTOCOL_ERROR": ["protocol"],
    "TLS_ERROR": ["tls"],
    "TLS_CERT_INVALID": ["tls"],
    "TIMEOUT": ["timeout"],
    "READ_TIMEOUT": ["timeout"],
    "WHOLE_PROBE_TIMEOUT": ["timeout"],
    "UNKNOWN_FAILURE": ["other"],
]

private enum HelperMode: String {
    case status
    case explain
}

private struct ParsedArgs {
    let mode: HelperMode
    let timeoutSeconds: Double
    let lang: String?
}

private struct ExplainRequest {
    let code: String
    let category: String
    let lang: String
}

private struct HelperResponse: Encodable {
    struct ExplanationPayload: Encodable {
        let probableCause: String
        let safeHint: String

        enum CodingKeys: String, CodingKey {
            case probableCause = "probable_cause"
            case safeHint = "safe_hint"
        }
    }

    let schema: String = helperSchema
    let version: Int = helperSchemaVersion
    let mode: String
    let ok: Bool
    let available: Bool
    let status: String
    let reason: String
    let frameworkCompiled: Bool
    let osSupported: Bool
    let supportedLanguages: [String]
    let explanation: ExplanationPayload?

    enum CodingKeys: String, CodingKey {
        case schema
        case version
        case mode
        case ok
        case available
        case status
        case reason
        case frameworkCompiled = "framework_compiled"
        case osSupported = "os_supported"
        case supportedLanguages = "supported_languages"
        case explanation
    }

    func encode(to encoder: Encoder) throws {
        var container = encoder.container(keyedBy: CodingKeys.self)
        try container.encode(schema, forKey: .schema)
        try container.encode(version, forKey: .version)
        try container.encode(mode, forKey: .mode)
        try container.encode(ok, forKey: .ok)
        try container.encode(available, forKey: .available)
        try container.encode(status, forKey: .status)
        try container.encode(reason, forKey: .reason)
        try container.encode(frameworkCompiled, forKey: .frameworkCompiled)
        try container.encode(osSupported, forKey: .osSupported)
        try container.encode(supportedLanguages, forKey: .supportedLanguages)
        try container.encode(explanation, forKey: .explanation)
    }
}

private final class OutputGate: @unchecked Sendable {
    private let lock = NSLock()
    private var finished = false

    func emitAndExit(_ response: HelperResponse, exitCode: Int32) -> Never {
        lock.lock()
        let alreadyFinished = finished
        if !alreadyFinished {
            finished = true
        }
        lock.unlock()

        if !alreadyFinished {
            let encoder = JSONEncoder()
            encoder.outputFormatting = [.sortedKeys, .withoutEscapingSlashes]
            if let data = try? encoder.encode(response),
               var line = String(data: data, encoding: .utf8) {
                line.append("\n")
                FileHandle.standardOutput.write(Data(line.utf8))
            } else {
                let fallback = "{\"schema\":\"\(helperSchema)\",\"version\":1,\"mode\":\"status\",\"ok\":false,\"available\":false,\"status\":\"helper_failed\",\"reason\":\"helper_failed\",\"framework_compiled\":false,\"os_supported\":false,\"supported_languages\":[],\"explanation\":null}\n"
                FileHandle.standardOutput.write(Data(fallback.utf8))
            }
        }
        fflush(nil)
        _exit(exitCode)
    }
}

private func parseArgs(_ argv: [String]) -> ParsedArgs? {
    guard argv.count >= 2 else { return nil }
    guard let mode = HelperMode(rawValue: argv[1]) else { return nil }

    var timeout = defaultTimeoutSeconds
    var lang: String? = nil
    var index = 2

    while index < argv.count {
        let arg = argv[index]
        switch arg {
        case "--timeout":
            index += 1
            guard index < argv.count,
                  let parsed = Double(argv[index]),
                  parsed.isFinite,
                  parsed >= minTimeoutSeconds,
                  parsed <= maxTimeoutSeconds else {
                return nil
            }
            timeout = parsed
        case "--lang":
            guard mode == .status else { return nil }
            index += 1
            guard index < argv.count, allowedLanguages.contains(argv[index]) else {
                return nil
            }
            lang = argv[index]
        default:
            return nil
        }
        index += 1
    }

    return ParsedArgs(mode: mode, timeoutSeconds: timeout, lang: lang)
}

private func readExplainRequest() -> ExplainRequest? {
    let stdinData = FileHandle.standardInput.readData(ofLength: maxInputBytes + 1)
    guard !stdinData.isEmpty, stdinData.count <= maxInputBytes else {
        return nil
    }
    guard let object = try? JSONSerialization.jsonObject(with: stdinData, options: []),
          let dict = object as? [String: Any] else {
        return nil
    }
    let expectedKeys: Set<String> = ["schema", "version", "code", "category", "lang"]
    guard Set(dict.keys) == expectedKeys else {
        return nil
    }
    guard let schema = dict["schema"] as? String, schema == helperSchema else {
        return nil
    }
    guard let versionNumber = dict["version"] as? NSNumber,
          CFGetTypeID(versionNumber) != CFBooleanGetTypeID(),
          versionNumber.intValue == helperSchemaVersion,
          versionNumber.doubleValue == Double(helperSchemaVersion) else {
        return nil
    }
    guard let code = dict["code"] as? String,
          let category = dict["category"] as? String,
          let lang = dict["lang"] as? String else {
        return nil
    }
    guard allowedLanguages.contains(lang),
          let allowedCategories = allowedCodeCategories[code],
          allowedCategories.contains(category) else {
        return nil
    }
    return ExplainRequest(code: code, category: category, lang: lang)
}

private func normalizePlainText(_ text: String) -> String {
    let collapsed = text
        .replacingOccurrences(of: "\\s+", with: " ", options: .regularExpression)
        .trimmingCharacters(in: .whitespacesAndNewlines)
    if collapsed.count <= maxFieldChars {
        return collapsed
    }
    let idx = collapsed.index(collapsed.startIndex, offsetBy: maxFieldChars)
    return String(collapsed[..<idx]).trimmingCharacters(in: .whitespacesAndNewlines)
}

#if canImport(FoundationModels)

#if FOUNDATION_MODELS_GENERABLE_MACRO
@available(macOS 26.0, *)
@Generable(description: "Brief plain-text explanation and safe diagnostic hint for a saved failure code.")
private struct StructuredExplanation: Sendable {
    @Guide(description: "One or two short plain-text sentences explaining the probable technical cause. No markup, no URLs, no paths, no commands.")
    var probableCause: String

    @Guide(description: "One or two short plain-text sentences giving a safe non-invasive hint. No markup, no commands, no decisions, and no bypass advice.")
    var safeHint: String
}
#else
@available(macOS 26.0, *)
private struct StructuredExplanation: Generable, Sendable {
    var probableCause: String
    var safeHint: String

    static var generationSchema: GenerationSchema {
        GenerationSchema(
            type: Self.self,
            description: "Brief plain-text explanation and safe diagnostic hint for a saved failure code.",
            properties: [
                GenerationSchema.Property(
                    name: "probableCause",
                    description: "One or two short plain-text sentences explaining the probable technical cause. No markup, no URLs, no paths, no commands.",
                    type: String.self
                ),
                GenerationSchema.Property(
                    name: "safeHint",
                    description: "One or two short plain-text sentences giving a safe non-invasive hint. No markup, no commands, no decisions, and no bypass advice.",
                    type: String.self
                ),
            ]
        )
    }

    init(probableCause: String, safeHint: String) {
        self.probableCause = probableCause
        self.safeHint = safeHint
    }

    init(_ content: GeneratedContent) throws {
        self.probableCause = try content.value(String.self, forProperty: "probableCause")
        self.safeHint = try content.value(String.self, forProperty: "safeHint")
    }

    var generatedContent: GeneratedContent {
        GeneratedContent(properties: [
            "probableCause": probableCause,
            "safeHint": safeHint,
        ])
    }
}
#endif

@available(macOS 26.0, *)
private func localeFor(_ lang: String) -> Locale {
    switch lang {
    case "ru":
        return Locale(identifier: "ru_RU")
    default:
        return Locale(identifier: "en_US")
    }
}

@available(macOS 26.0, *)
private func supportedLanguagesList(_ model: SystemLanguageModel) -> [String] {
    var result: [String] = []
    if model.supportsLocale(localeFor("en")) {
        result.append("en")
    }
    if model.supportsLocale(localeFor("ru")) {
        result.append("ru")
    }
    return result
}

@available(macOS 26.0, *)
private func unavailabilityReason(_ reason: SystemLanguageModel.Availability.UnavailableReason) -> String {
    switch reason {
    case .deviceNotEligible:
        return "device_not_eligible"
    case .appleIntelligenceNotEnabled:
        return "apple_intelligence_not_enabled"
    case .modelNotReady:
        return "model_not_ready"
    @unknown default:
        return "model_unavailable"
    }
}

@available(macOS 26.0, *)
private func inspectStatus(lang: String?) -> HelperResponse {
    let model = SystemLanguageModel.default
    switch model.availability {
    case .available:
        let languages = supportedLanguagesList(model)
        if let lang, !model.supportsLocale(localeFor(lang)) {
            return HelperResponse(
                mode: HelperMode.status.rawValue,
                ok: false,
                available: false,
                status: "unavailable",
                reason: "unsupported_language",
                frameworkCompiled: true,
                osSupported: true,
                supportedLanguages: languages,
                explanation: nil
            )
        }
        return HelperResponse(
            mode: HelperMode.status.rawValue,
            ok: true,
            available: true,
            status: "available",
            reason: "available",
            frameworkCompiled: true,
            osSupported: true,
            supportedLanguages: languages,
            explanation: nil
        )
    case .unavailable(let reason):
        return HelperResponse(
            mode: HelperMode.status.rawValue,
            ok: false,
            available: false,
            status: "unavailable",
            reason: unavailabilityReason(reason),
            frameworkCompiled: true,
            osSupported: true,
            supportedLanguages: [],
            explanation: nil
        )
    }
}

@available(macOS 26.0, *)
private enum LocalGenerationFailure: Error {
    case timedOut
    case mapped(String)
}

@available(macOS 26.0, *)
private func mapGenerationError(_ error: Error) -> String {
    if error is CancellationError {
        return "timeout"
    }
    if let local = error as? LocalGenerationFailure {
        switch local {
        case .timedOut:
            return "timeout"
        case .mapped(let code):
            return code
        }
    }
    if let genError = error as? LanguageModelSession.GenerationError {
        switch genError {
        case .exceededContextWindowSize:
            return "context_window_exceeded"
        case .assetsUnavailable:
            return "assets_unavailable"
        case .guardrailViolation:
            return "guardrail_violation"
        case .unsupportedLanguageOrLocale:
            return "unsupported_language"
        case .decodingFailure:
            return "decoding_failure"
        case .rateLimited:
            return "rate_limited"
        case .refusal:
            return "refusal"
        case .unsupportedGuide, .concurrentRequests:
            return "generation_failed"
        @unknown default:
            return "generation_failed"
        }
    }
    return "generation_failed"
}

@available(macOS 26.0, *)
private func buildInstructions(for request: ExplainRequest) -> String {
    let languageRule = request.lang == "ru"
        ? "Write both fields strictly in Russian."
        : "Write both fields strictly in English."
    var rules = [
        "You explain a single closed failure code from an offline HTTP proxy check report.",
        languageRule,
        "Output plain text only: no Markdown, no HTML, no bullet lists, no headings, no backticks.",
        "Do not invent URLs, IP addresses, file paths, or command-line instructions.",
        "Do not make automated decisions or tell the user which CLI commands to run.",
        "Keep probableCause and safeHint concise (1 to 2 short sentences each).",
    ]
    if serviceRefusalCodes.contains(request.code) || serviceRefusalCategories.contains(request.category) {
        rules.append(
            "This failure is a service refusal or rate limit. Never suggest bypassing blocks, switching IP addresses or proxies, rotating exits, solving captchas, or changing client identity or headers."
        )
    }
    return rules.joined(separator: " ")
}

@available(macOS 26.0, *)
private func generateExplanation(
    request: ExplainRequest,
    timeoutSeconds: Double
) async -> HelperResponse {
    let model = SystemLanguageModel.default
    switch model.availability {
    case .available:
        let languages = supportedLanguagesList(model)
        guard model.supportsLocale(localeFor(request.lang)) else {
            return HelperResponse(
                mode: HelperMode.explain.rawValue,
                ok: false,
                available: false,
                status: "unavailable",
                reason: "unsupported_language",
                frameworkCompiled: true,
                osSupported: true,
                supportedLanguages: languages,
                explanation: nil
            )
        }

        let instructions = buildInstructions(for: request)
        let prompt = "Failure code: \(request.code)\nCategory: \(request.category)\nLanguage: \(request.lang)\nExplain the probable cause and one safe diagnostic hint."

        do {
            let generated = try await withThrowingTaskGroup(of: StructuredExplanation.self) { group in
                group.addTask {
                    let session = LanguageModelSession(model: model, instructions: instructions)
                    let options = GenerationOptions(sampling: .greedy, maximumResponseTokens: 220)
                    let response = try await session.respond(
                        to: prompt,
                        generating: StructuredExplanation.self,
                        options: options
                    )
                    return response.content
                }
                group.addTask {
                    let nanos = UInt64((timeoutSeconds * 1_000_000_000.0).rounded())
                    try await Task.sleep(nanoseconds: nanos)
                    throw LocalGenerationFailure.timedOut
                }
                guard let first = try await group.next() else {
                    throw LocalGenerationFailure.mapped("generation_failed")
                }
                group.cancelAll()
                return first
            }

            let cause = normalizePlainText(generated.probableCause)
            let hint = normalizePlainText(generated.safeHint)
            guard !cause.isEmpty, !hint.isEmpty else {
                return HelperResponse(
                    mode: HelperMode.explain.rawValue,
                    ok: false,
                    available: true,
                    status: "error",
                    reason: "decoding_failure",
                    frameworkCompiled: true,
                    osSupported: true,
                    supportedLanguages: languages,
                    explanation: nil
                )
            }

            return HelperResponse(
                mode: HelperMode.explain.rawValue,
                ok: true,
                available: true,
                status: "ok",
                reason: "ok",
                frameworkCompiled: true,
                osSupported: true,
                supportedLanguages: languages,
                explanation: HelperResponse.ExplanationPayload(
                    probableCause: cause,
                    safeHint: hint
                )
            )
        } catch {
            let reason = mapGenerationError(error)
            let isTimeout = reason == "timeout"
            return HelperResponse(
                mode: HelperMode.explain.rawValue,
                ok: false,
                available: true,
                status: isTimeout ? "timeout" : "error",
                reason: reason,
                frameworkCompiled: true,
                osSupported: true,
                supportedLanguages: languages,
                explanation: nil
            )
        }
    case .unavailable(let reason):
        return HelperResponse(
            mode: HelperMode.explain.rawValue,
            ok: false,
            available: false,
            status: "unavailable",
            reason: unavailabilityReason(reason),
            frameworkCompiled: true,
            osSupported: true,
            supportedLanguages: [],
            explanation: nil
        )
    }
}

#endif

private func runMain() async -> Never {
    let gate = OutputGate()
    guard let parsed = parseArgs(CommandLine.arguments) else {
        gate.emitAndExit(
            HelperResponse(
                mode: HelperMode.status.rawValue,
                ok: false,
                available: false,
                status: "invalid_request",
                reason: "invalid_request",
                frameworkCompiled: false,
                osSupported: false,
                supportedLanguages: [],
                explanation: nil
            ),
            exitCode: 2
        )
    }

    let request: ExplainRequest?
    if parsed.mode == .explain {
        guard let parsedRequest = readExplainRequest() else {
            gate.emitAndExit(
                HelperResponse(
                    mode: HelperMode.explain.rawValue,
                    ok: false,
                    available: false,
                    status: "invalid_request",
                    reason: "invalid_request",
                    frameworkCompiled: false,
                    osSupported: false,
                    supportedLanguages: [],
                    explanation: nil
                ),
                exitCode: 2
            )
        }
        request = parsedRequest
    } else {
        request = nil
    }

    let deadline = DispatchTime.now() + parsed.timeoutSeconds + 0.5
    let modeRaw = parsed.mode.rawValue
    DispatchQueue.global(qos: .userInitiated).asyncAfter(deadline: deadline) {
        #if canImport(FoundationModels)
        let compiled = true
        #else
        let compiled = false
        #endif
        gate.emitAndExit(
            HelperResponse(
                mode: modeRaw,
                ok: false,
                available: false,
                status: "timeout",
                reason: "timeout",
                frameworkCompiled: compiled,
                osSupported: false,
                supportedLanguages: [],
                explanation: nil
            ),
            exitCode: 0
        )
    }

    #if canImport(FoundationModels)
    if #available(macOS 26.0, *) {
        switch parsed.mode {
        case .status:
            let response = inspectStatus(lang: parsed.lang)
            gate.emitAndExit(response, exitCode: 0)
        case .explain:
            guard let explainRequest = request else {
                gate.emitAndExit(
                    HelperResponse(
                        mode: HelperMode.explain.rawValue,
                        ok: false,
                        available: false,
                        status: "invalid_request",
                        reason: "invalid_request",
                        frameworkCompiled: true,
                        osSupported: true,
                        supportedLanguages: [],
                        explanation: nil
                    ),
                    exitCode: 2
                )
            }
            let response = await generateExplanation(
                request: explainRequest,
                timeoutSeconds: parsed.timeoutSeconds
            )
            gate.emitAndExit(response, exitCode: 0)
        }
    } else {
        gate.emitAndExit(
            HelperResponse(
                mode: parsed.mode.rawValue,
                ok: false,
                available: false,
                status: "unavailable",
                reason: "unsupported_os",
                frameworkCompiled: true,
                osSupported: false,
                supportedLanguages: [],
                explanation: nil
            ),
            exitCode: 0
        )
    }
    #else
    gate.emitAndExit(
        HelperResponse(
            mode: parsed.mode.rawValue,
            ok: false,
            available: false,
            status: "unavailable",
            reason: "sdk_unavailable",
            frameworkCompiled: false,
            osSupported: false,
            supportedLanguages: [],
            explanation: nil
        ),
        exitCode: 0
    )
    #endif
}

await runMain()

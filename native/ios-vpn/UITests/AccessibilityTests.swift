// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import XCTest

final class AccessibilityTests: XCTestCase {
    @MainActor
    func testAccessiblePowerAndStatusThroughConnectionAndSwitch() {
        let app = XCUIApplication()
        app.launchArguments = ["--screen", "interactive", "-AppleLanguages", "(en)", "-AppleLocale", "en_US"]
        app.launch()
        defer { app.terminate() }
        let power = app.buttons["vpn_power_button"]
        let status = app.descendants(matching: .any)["vpn_status"]
        let country = app.buttons["vpn_country"]
        let change = app.buttons["vpn_switch_server"]
        XCTAssertTrue(power.waitForExistence(timeout: 20))
        XCTAssertTrue(status.exists)
        let before = status.label
        power.tap()
        let changing = expectation(for: NSPredicate(format: "exists == true AND label != %@", before), evaluatedWith: status)
        wait(for: [changing], timeout: 10)
        XCTAssertTrue(power.exists)
        XCTAssertTrue(country.exists)
        XCTAssertTrue(change.waitForExistence(timeout: 15))
        let first = country.label
        change.tap()
        XCTAssertTrue(power.exists)
        XCTAssertTrue(status.exists)
        let switched = expectation(for: NSPredicate(format: "exists == true AND label != %@", first), evaluatedWith: country)
        wait(for: [switched], timeout: 15)
        XCTAssertTrue(change.waitForExistence(timeout: 15))
        XCTAssertNotEqual(country.label, first)
        power.tap()
        let stopped = expectation(for: NSPredicate(format: "exists == true AND label == %@", before), evaluatedWith: status)
        wait(for: [stopped], timeout: 10)
        XCTAssertTrue(power.exists)
    }
}

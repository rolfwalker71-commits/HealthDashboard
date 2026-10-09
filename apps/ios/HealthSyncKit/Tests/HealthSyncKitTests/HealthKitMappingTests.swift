#if canImport(HealthKit)
import Foundation
import HealthKit
import Testing
@testable import HealthSyncKit

@Suite("HealthKit-Zuordnung")
struct HealthKitMappingTests {
    let service = HealthKitService()

    @Test func everyCatalogUnitKeyIsMapped() throws {
        let catalog = try Catalog.bundled()
        for key in catalog.units { #expect(UnitMapper.unit(for: key) != nil, "Einheit \(key)") }
        #expect(UnitMapper.unit(for: "quatsch") == nil)
    }

    /// Jeder Katalogtyp, den das SDK kennt, muss zur Katalogeinheit passen (sonst würde doubleValue(for:) abstürzen).
    @Test func knownQuantityTypesAreCompatibleWithTheirUnit() throws {
        let catalog = try Catalog.bundled()
        var unknown: [String] = []
        var mismatched: [String] = []
        for t in catalog.syncTypes where t.kind == "quantity" {
            let sdkType = HKQuantityType.quantityType(forIdentifier: HKQuantityTypeIdentifier(rawValue: t.id))
            if sdkType == nil { unknown.append(t.id); continue }
            if service.sampleType(for: t) == nil { mismatched.append("\(t.id) [\(t.unit ?? "")]") }
        }
        print("Vom SDK unbekannte Quantity-Typen: \(unknown)")
        #expect(mismatched.isEmpty, "Einheit passt nicht: \(mismatched)")
    }

    @Test func categoryTypesResolveOrAreReportedUnsupported() throws {
        let catalog = try Catalog.bundled()
        var unknown: [String] = []
        for t in catalog.syncTypes where t.kind == "category" {
            if service.sampleType(for: t) == nil { unknown.append(t.id) }
        }
        print("Vom SDK unbekannte Category-Typen: \(unknown)")
        #expect(unknown.count < 10)
    }

    @Test func nonSyncTypesNeverResolve() throws {
        let catalog = try Catalog.bundled()
        let resolved = service.readTypes(in: catalog)
        #expect(resolved.count <= catalog.syncTypes.count)
        for t in catalog.adapterTypes + catalog.localOnlyTypes { #expect(service.sampleType(for: t) == nil) }
    }

    @Test func quantitySampleMapsToDTOWithCatalogUnit() throws {
        let type = HKQuantityType(.heartRate)
        let unit = UnitMapper.unit(for: "count/min")!
        let sample = HKQuantitySample(type: type, quantity: HKQuantity(unit: unit, doubleValue: 61),
                                      start: Date(timeIntervalSince1970: 1000), end: Date(timeIntervalSince1970: 1001),
                                      metadata: ["HKWasUserEntered": true, "Zahl": 3, "Bruch": 1.5, "Text": "x", "Datum": Date()])
        let dto = try #require(HealthKitService.dto(for: sample, unit: unit, unitKey: "count/min"))
        #expect(dto.value == 61 && dto.unit == "count/min" && dto.categoryValue == nil)
        #expect(dto.hkUUID == sample.uuid)
        #expect(dto.metadata?["HKWasUserEntered"] == .bool(true))
        #expect(dto.metadata?["Zahl"] == .int(3))
        #expect(dto.metadata?["Bruch"] == .double(1.5))
        #expect(dto.metadata?["Text"] == .string("x"))
        #expect(dto.metadata?["Datum"] == nil)
    }

    @Test func incompatibleUnitIsSkippedInsteadOfCrashing() {
        let sample = HKQuantitySample(type: HKQuantityType(.heartRate),
                                      quantity: HKQuantity(unit: UnitMapper.unit(for: "count/min")!, doubleValue: 60),
                                      start: Date(), end: Date())
        #expect(HealthKitService.dto(for: sample, unit: UnitMapper.unit(for: "kg"), unitKey: "kg") == nil)
    }

    @Test func categorySampleMapsValue() throws {
        let sample = HKCategorySample(type: HKCategoryType(.sleepAnalysis), value: HKCategoryValueSleepAnalysis.asleepDeep.rawValue,
                                      start: Date(timeIntervalSince1970: 0), end: Date(timeIntervalSince1970: 60))
        let dto = try #require(HealthKitService.dto(for: sample, unit: nil, unitKey: nil))
        #expect(dto.categoryValue == 4 && dto.value == nil && dto.unit == nil)
    }

    @Test func anchorSurvivesBase64Roundtrip() throws {
        let anchor = HKQueryAnchor(fromValue: 1234)
        let text = try #require(HealthKitService.encodeAnchor(anchor))
        let back = try #require(HealthKitService.decodeAnchor(text))
        #expect(back == anchor)
        #expect(HealthKitService.decodeAnchor("kein base64!") == nil)
        #expect(HealthKitService.decodeAnchor(nil) == nil)
    }
}
#endif

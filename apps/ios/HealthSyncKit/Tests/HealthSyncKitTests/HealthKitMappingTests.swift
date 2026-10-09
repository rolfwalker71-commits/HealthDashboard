#if canImport(HealthKit)
import Foundation
import CoreLocation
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

    @Test func unsupportedAndLocalOnlyTypesNeverResolve() throws {
        let catalog = try Catalog.bundled()
        let resolved = service.readTypes(in: catalog)
        #expect(resolved.count <= catalog.importTypes.count)
        for t in catalog.adapterTypes + catalog.unsupportedTypes + catalog.localOnlyTypes {
            #expect(service.sampleType(for: t) == nil) // nur Quantity und Category
        }
        for t in catalog.unsupportedTypes + catalog.localOnlyTypes { #expect(service.objectType(for: t) == nil) }
    }

    @Test func adapterTypesAreRequestedForReading() throws {
        let catalog = try Catalog.bundled()
        let resolved = service.readTypes(in: catalog)
        #expect(resolved.contains(HKObjectType.workoutType()))
        #expect(resolved.contains(HKSeriesType.workoutRoute()))
        #expect(resolved.contains(HKObjectType.electrocardiogramType()))
        #expect(resolved.contains(HKObjectType.activitySummaryType()))
        // Herzschlagserien und Audiogramme werden nicht angefragt.
        #expect(!resolved.contains(HKSeriesType.heartbeat()))
        #expect(!resolved.contains(HKObjectType.audiogramSampleType()))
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

    @Test func workoutActivityNamesAreStableEnglishIdentifiers() {
        let expected: [(HKWorkoutActivityType, String)] = [
            (.running, "running"), (.cycling, "cycling"), (.walking, "walking"), (.hiking, "hiking"),
            (.swimming, "swimming"), (.traditionalStrengthTraining, "traditionalStrengthTraining"),
            (.highIntensityIntervalTraining, "highIntensityIntervalTraining"), (.rowing, "rowing"),
            (.yoga, "yoga"), (.downhillSkiing, "downhillSkiing"), (.curling, "other"),
        ]
        for (type, name) in expected { #expect(HealthKitService.activityName(for: type) == name) }
        #expect(Int(HKWorkoutActivityType.running.rawValue) == 37)
    }

    @Test func ecgClassificationsMapToStableIdentifiers() {
        let all: [(HKElectrocardiogram.Classification, String)] = [
            (.notSet, "notSet"), (.sinusRhythm, "sinusRhythm"), (.atrialFibrillation, "atrialFibrillation"),
            (.inconclusiveLowHeartRate, "inconclusiveLowHeartRate"), (.inconclusiveHighHeartRate, "inconclusiveHighHeartRate"),
            (.inconclusivePoorReading, "inconclusivePoorReading"), (.inconclusiveOther, "inconclusiveOther"),
            (.unrecognized, "unrecognized"),
        ]
        for (c, name) in all { #expect(HealthKitService.ecgClassification(c) == name) }
    }

    @Test func routePointsKeepOnlyValidCoordinatesAndDropInvalidFields() throws {
        let good = CLLocation(coordinate: CLLocationCoordinate2D(latitude: 47.37, longitude: 8.54), altitude: 410,
                              horizontalAccuracy: 5, verticalAccuracy: 3, course: 90, speed: 2.5,
                              timestamp: Date(timeIntervalSince1970: 100))
        let p = try #require(HealthKitService.routePoint(good))
        #expect(p.lat == 47.37 && p.lon == 8.54 && p.alt == 410 && p.hAcc == 5 && p.vAcc == 3)
        #expect(p.speed == 2.5 && p.course == 90 && p.t == Date(timeIntervalSince1970: 100))

        let invalid = CLLocation(coordinate: CLLocationCoordinate2D(latitude: 47, longitude: 8), altitude: 0,
                                 horizontalAccuracy: -1, verticalAccuracy: 1, timestamp: Date())
        #expect(HealthKitService.routePoint(invalid) == nil)

        let partial = CLLocation(coordinate: CLLocationCoordinate2D(latitude: 47, longitude: 8), altitude: 5,
                                 horizontalAccuracy: 10, verticalAccuracy: -1, course: -1, speed: -1, timestamp: Date())
        let q = try #require(HealthKitService.routePoint(partial))
        #expect(q.alt == nil && q.vAcc == nil && q.speed == nil && q.course == nil && q.hAcc == 10)
    }

    /// Der Initialisierer ist veraltet, für ein Testobjekt ohne Gerät aber der einfachste Weg.
    @available(macOS, deprecated: 14.0) @available(iOS, deprecated: 17.0)
    @Test func workoutMapsBasicFieldsAndMetadata() throws {
        let start = Date(timeIntervalSince1970: 1_700_000_000)
        let workout = HKWorkout(
            activityType: .running, start: start, end: start.addingTimeInterval(1800), workoutEvents: nil,
            totalEnergyBurned: nil, totalDistance: nil,
            metadata: [HKMetadataKeyIndoorWorkout: true,
                       HKMetadataKeyElevationAscended: HKQuantity(unit: .meter(), doubleValue: 120), "Text": "x"])
        let dto = HealthKitService.workoutDTO(for: workout, info: AdapterInfo())
        #expect(dto.hkUUID == workout.uuid && dto.activityType == 37 && dto.activityName == "running")
        #expect(dto.durationS == 1800 && dto.indoor == true && dto.elevationGainM == 120)
        #expect(dto.metadata?["Text"] == .string("x") && dto.metadata?["HKIndoorWorkout"] == .bool(true))
        #expect(dto.statistics.isEmpty && dto.distanceM == nil)
    }

    @Test func activityDayStringIsZeroPadded() {
        #expect(ActivityPlanner.format(year: 2026, month: 1, day: 5) == "2026-01-05")
    }
}
#endif

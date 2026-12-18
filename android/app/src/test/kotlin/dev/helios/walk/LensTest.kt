package dev.helios.walk

import dev.helios.walk.domain.*
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.*
import org.junit.Test
import java.io.File
import java.time.OffsetDateTime

class LensTest {
    private val root = File(requireNotNull(System.getProperty("helios.contracts")))
    private val sample = wire.decodeFromString<LensInput>(File(root, "lens-reference.json").readText())
    private val draft = Measurements.example(sample)

    @Test fun renderedMarksRemainExactAfterEditingAndEncoding() {
        assertEquals(sample, draft.input(1000, 720))
        val updated = draft.mark(Anchor.Base, Marking().pixel(Pair2(24.0, 321.5)))
        assertEquals(Pair2(24.0, 321.5), updated.input(1000, 720).calibration?.base)
        assertEquals(sample, draft.input(1000, 720))
        val keys = wire.parseToJsonElement(wire.encodeToString(sample)).jsonObject.keys
        assertTrue(keys.none { it.lowercase() in listOf("exif", "image", "photo", "uri", "bitmap", "ownerkey") })
    }

    @Test fun reconstructionIsInsideMeasuredWindow() {
        val result = wire.decodeFromString<Envelope<LensResult>>(File(root, "fixtures/lens.json").readText()).data
        val candidate = result.candidates.single()
        val chosen = OffsetDateTime.parse(candidate.time)
        assertTrue(chosen in OffsetDateTime.parse(candidate.start)..OffsetDateTime.parse(candidate.end))
        assertEquals("09:40", timeOf(candidate.time))
        assertTrue(requireNotNull(result.checkErrorM) < .0001)
        assertTrue(requireNotNull(result.reprojectionErrorPx) < .001)
        assertTrue(requireNotNull(candidate.bearingResidualDeg) < sample.bearingToleranceDeg)
    }

    @Test fun panZoomAndExifQuarterTurnsHaveAnExactInverse() {
        for (turns in 0..3) for (mirror in listOf(true, false)) for (zoom in listOf(1.0, 3.8, 8.0)) {
            val frame = ImageFrame(1000, 720, 731.0, 539.0, turns, mirror, zoom, Pair2(-41.0, 27.0))
            val cal = requireNotNull(sample.calibration)
            for (point in cal.controls.map { it.pixel } + listOf(cal.base, cal.tip, requireNotNull(cal.top))) {
                val original = requireNotNull(frame.toOriginal(frame.toScreen(point)))
                assertEquals(point.x, original.x, 1e-9)
                assertEquals(point.y, original.y, 1e-9)
            }
        }
        assertNull(ImageFrame(1000, 720, 1000.0, 1000.0).toOriginal(Pair2(30.0, 20.0)))
    }

    @Test fun rawPixelRatiosCannotReplaceGroundCalibration() {
        listOf(
            draft.copy(marks = emptyMap()), draft.mark(Anchor.C, draft.marks.getValue(Anchor.D)),
            draft.mark(Anchor.Base, draft.marks.getValue(Anchor.Tip)), draft.mark(Anchor.Top, Marking("1200", "0")),
            draft.mark(Anchor.A, Marking("1", "2", "", "3")), draft.copy(north = "361"),
        ).forEach { invalid -> assertThrows(IllegalArgumentException::class.java) { invalid.input(1000, 720) } }
        val northUnknown = draft.copy(north = "").input(1000, 720)
        assertNull(northUnknown.calibration?.northDeg)
        assertNull(northUnknown.lengthM)
        assertNull(northUnknown.bearingDeg)
    }

    @Test fun measurementAndDateBoundsFailLocally() {
        val manual = draft.copy(length = "2,42", shadow = "359.9", end = draft.day.plusDays(6))
        assertNull(manual.input().calibration)
        assertEquals(2.42, requireNotNull(manual.input().lengthM), 0.0)
        assertEquals(359.9, requireNotNull(manual.input().bearingDeg), 0.0)
        assertNull(manual.copy(shadow = "").input().bearingDeg)
        listOf(
            manual.copy(length = "0"), manual.copy(height = "Infinity"), manual.copy(uncertainty = "-0.1"),
            manual.copy(tolerance = "NaN"), manual.copy(end = draft.day.plusDays(7)),
            manual.copy(end = draft.day.minusDays(1)), manual.copy(longitude = "-20"), manual.copy(latitude = ""),
        ).forEach { invalid -> assertThrows(IllegalArgumentException::class.java) { invalid.input() } }
    }
}

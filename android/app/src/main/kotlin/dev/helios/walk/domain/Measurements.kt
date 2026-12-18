package dev.helios.walk.domain

import java.time.LocalDate

enum class Anchor(val title: String, val key: String, val ground: Boolean = false) {
    Base("Base", "B"), Tip("Shadow tip", "S"), Top("Top", "T"),
    A("Point 1", "1", true), B("Point 2", "2", true),
    C("Point 3", "3", true), D("Point 4", "4", true), Check("Check", "✓", true),
}

private val controls = listOf(Anchor.A, Anchor.B, Anchor.C, Anchor.D)

private fun String.number(min: Double, max: Double, name: String): Double {
    val value = trim().replace(',', '.').toDoubleOrNull()
    require(value != null && value in min..max) { "Enter $name from $min to $max." }
    return value
}

data class Marking(
    val u: String = "", val v: String = "", val x: String = "", val y: String = "",
) {
    fun pixel(point: Pair2) = copy(u = point.x.fixed(3), v = point.y.fixed(3))
    fun ground(point: Pair2) = copy(x = point.x.toString(), y = point.y.toString())
    fun point() = runCatching { Pair2(u.toDouble(), v.toDouble()) }.getOrNull()
    fun empty() = u.isBlank() && v.isBlank() && x.isBlank() && y.isBlank()
}

data class Measurements(
    val latitude: String, val longitude: String, val day: LocalDate, val end: LocalDate? = null,
    val height: String = "", val length: String = "", val uncertainty: String = "0.05",
    val tolerance: String = "5", val shadow: String = "", val north: String = "",
    val marks: Map<Anchor, Marking> = emptyMap(),
) {
    companion object {
        fun initial(point: Coord, day: LocalDate) = Measurements(point.y.toString(), point.x.toString(), day)

        fun example(input: LensInput): Measurements {
            val calibration = requireNotNull(input.calibration)
            return initial(input.location, LocalDate.parse(input.date)).copy(
                height = input.heightM.toString(),
                uncertainty = input.uncertaintyM.toString(),
                tolerance = input.bearingToleranceDeg.toString(),
                north = calibration.northDeg?.toString().orEmpty(),
                marks = buildMap {
                    put(Anchor.Base, Marking().pixel(calibration.base))
                    put(Anchor.Tip, Marking().pixel(calibration.tip))
                    calibration.top?.let { put(Anchor.Top, Marking().pixel(it)) }
                    controls.zip(calibration.controls).forEach { (key, control) ->
                        put(key, Marking().pixel(control.pixel).ground(control.ground))
                    }
                    calibration.check?.let { put(Anchor.Check, Marking().pixel(it.pixel).ground(it.ground)) }
                },
            )
        }
    }

    fun location() = Coord(longitude.number(68.0, 98.0, "longitude"), latitude.number(6.0, 38.0, "latitude"))

    fun mark(key: Anchor, value: Marking) = copy(marks = marks + (key to value))

    fun input(width: Int? = null, heightPx: Int? = null): LensInput {
        require(day.year in 2000..2100 && (end == null || end.year <= 2100 && end in day..day.plusDays(6))) {
            "Choose one day or up to seven consecutive dates in 2000–2100."
        }
        val calibration = if (width != null && heightPx != null) calibration(width, heightPx) else null
        return LensInput(
            location = location(), date = day.toString(), endDate = end?.toString(), zone = "Asia/Kolkata",
            heightM = height.number(.02, 300.0, "vertical height in metres"),
            uncertaintyM = uncertainty.number(0.0, 10.0, "measurement uncertainty in metres"),
            bearingToleranceDeg = tolerance.number(.1, 90.0, "bearing tolerance in degrees"),
            lengthM = if (calibration == null) length.number(.02, 1000.0, "ground length in metres") else null,
            bearingDeg = if (calibration == null && shadow.isNotBlank()) shadow.number(0.0, 360.0, "shadow bearing") else null,
            calibration = calibration,
        )
    }

    private fun calibration(width: Int, height: Int): Calibration {
        fun point(anchor: Anchor): Pair2 {
            val p = marks[anchor]?.point()
            require(p != null && p.x in 0.0..width.toDouble() && p.y in 0.0..height.toDouble()) {
                "Mark ${anchor.title.lowercase()} inside the image."
            }
            return p
        }
        fun control(key: Anchor): Control {
            val pixel = point(key)
            val mark = marks.getValue(key)
            return Control(pixel, Pair2(
                mark.x.number(-2000.0, 2000.0, "${key.title} ground X"),
                mark.y.number(-2000.0, 2000.0, "${key.title} ground Y"),
            ))
        }
        val base = point(Anchor.Base)
        val tip = point(Anchor.Tip)
        require(base != tip) { "The base and shadow tip must be distinct." }
        val refs = controls.map(::control)
        require(refs.map { it.pixel }.distinct().size == 4 && refs.map { it.ground }.distinct().size == 4) {
            "Use four distinct, well-spaced points on level ground."
        }
        return Calibration(
            base, tip, if (marks[Anchor.Top]?.empty() == false) point(Anchor.Top) else null, refs,
            northDeg = north.takeIf { it.isNotBlank() }?.number(0.0, 360.0, "ground +Y bearing"),
            check = if (marks[Anchor.Check]?.empty() == false) control(Anchor.Check) else null,
        )
    }
}

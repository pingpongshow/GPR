package com.gpr1.app.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.gpr1.app.core.C_M_PER_NS
import com.gpr1.app.core.ColorMap
import com.gpr1.app.core.GainMode
import com.gpr1.app.core.ProcessingParams
import kotlin.math.roundToInt
import kotlin.math.sqrt

/** The Scan screen's processing drawer. Every change is applied immediately. */
@Composable
fun ProcessingControls(p: ProcessingParams, onChange: (ProcessingParams) -> Unit) {
    Column(
        Modifier
            .fillMaxWidth()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 20.dp)
            .navigationBarsPadding(),
        verticalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        Text("Processing", style = MaterialTheme.typography.titleLarge)

        SwitchRow("Dewow", p.dewow, { onChange(p.copy(dewow = it)) })
        if (p.dewow) {
            SliderRow(
                "Dewow window", p.dewowWindow.toFloat(), 5f..101f, "${p.dewowWindow} samples",
                { onChange(p.copy(dewowWindow = it.roundToInt() or 1)) },
            )
        }

        SliderRow(
            "Background removal",
            p.backgroundTraces.toFloat(),
            0f..256f,
            if (p.backgroundTraces == 0) "off" else "${p.backgroundTraces} traces",
            { onChange(p.copy(backgroundTraces = it.roundToInt())) },
        )

        Text("Gain", style = MaterialTheme.typography.titleSmall)
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            GainMode.entries.forEach { mode ->
                FilterChip(
                    selected = p.gainMode == mode,
                    onClick = { onChange(p.copy(gainMode = mode)) },
                    label = { Text(mode.label) },
                )
            }
        }
        when (p.gainMode) {
            GainMode.SEC -> {
                SliderRow(
                    "Linear a", p.gainLinear, 0f..0.5f, fmt("%.3f /ns", p.gainLinear),
                    { onChange(p.copy(gainLinear = it)) },
                )
                SliderRow(
                    "Exponential b", p.gainExp, 0f..0.05f, fmt("%.4f /ns", p.gainExp),
                    { onChange(p.copy(gainExp = it)) },
                )
            }
            GainMode.AGC -> SliderRow(
                "AGC window", p.agcWindow.toFloat(), 8f..256f, "${p.agcWindow} samples",
                { onChange(p.copy(agcWindow = it.roundToInt())) },
            )
            GainMode.OFF -> Unit
        }

        SliderRow("Contrast", p.contrast, 0.5f..10f, fmt("±%.1f σ", p.contrast), { onChange(p.copy(contrast = it)) })

        Text("Colour map", style = MaterialTheme.typography.titleSmall)
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            ColorMap.entries.forEach { cm ->
                FilterChip(
                    selected = p.colorMap == cm,
                    onClick = { onChange(p.copy(colorMap = cm)) },
                    label = { Text(cm.label) },
                )
            }
        }

        SliderRow(
            "Dielectric constant εr",
            p.epsR.toFloat(),
            1f..40f,
            fmt("%.1f  (v = %.3f m/ns)", p.epsR, C_M_PER_NS / sqrt(p.epsR)),
            { onChange(p.copy(epsR = (it * 10).roundToInt() / 10.0)) },
        )
        Text(
            "Typical εr: dry sand 3–5, concrete 5–9, moist soil 10–20, water 81.",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

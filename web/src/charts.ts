/** ECharts: register only what the app uses, and share the dark theme values. */
import { LineChart, ScatterChart } from 'echarts/charts'
import { GridComponent, MarkLineComponent, TooltipComponent } from 'echarts/components'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'

use([CanvasRenderer, LineChart, ScatterChart, GridComponent, MarkLineComponent, TooltipComponent])

export const colors = {
  accent: '#2DD4BF',
  win: '#60A5FA',
  loss: '#FB923C',
  line: '#252C38',
  muted: '#9AA4B2',
  text: '#E6EAF0',
  card: '#161B24',
}

export const tooltip = {
  backgroundColor: colors.card,
  borderColor: colors.line,
  textStyle: { color: colors.text, fontFamily: 'Inter' },
}

export const axisLabel = { color: colors.muted, fontFamily: 'Inter', fontSize: 12 }

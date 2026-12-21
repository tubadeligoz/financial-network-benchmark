import { useEffect, useRef } from 'react';
import * as echarts from 'echarts/core';
import { BarChart, LineChart, HeatmapChart } from 'echarts/charts';
import { GridComponent, TooltipComponent, LegendComponent, VisualMapComponent } from 'echarts/components';
import { SVGRenderer } from 'echarts/renderers';
import type { EChartsCoreOption } from 'echarts/core';
import { Download } from 'lucide-react';
echarts.use([BarChart, LineChart, HeatmapChart, GridComponent, TooltipComponent, LegendComponent, VisualMapComponent, SVGRenderer]);
/** SVG grafiğini ve tema/yeniden boyutlandırma gözlemcilerini yönetir; kapanırken kaynakları serbest bırakır. */
export function Chart({ title, option }: {
  title: string;
  option: EChartsCoreOption;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartInstanceRef = useRef<echarts.EChartsType | null>(null);
  useEffect(() => {
    if (!containerRef.current)
      return;
    const chart = echarts.init(containerRef.current, undefined, { renderer: 'svg' });
    chartInstanceRef.current = chart;
    const observer = new ResizeObserver(() => chart.resize());
    observer.observe(containerRef.current);
    const theme = new MutationObserver(() => {
      if (!containerRef.current)
        return;
      const color = getComputedStyle(containerRef.current).getPropertyValue('--muted').trim();
      chart.setOption({ textStyle: { color }, xAxis: { axisLabel: { color }, nameTextStyle: { color } }, yAxis: { axisLabel: { color }, nameTextStyle: { color } }, legend: { textStyle: { color } } });
    });
    const app = containerRef.current.closest('.app');
    if (app)
      theme.observe(app, { attributes: true, attributeFilter: ['class'] });
    return () => { observer.disconnect(); theme.disconnect(); chart.dispose(); chartInstanceRef.current = null; };
  }, []);
  useEffect(() => {
    if (!containerRef.current || !chartInstanceRef.current)
      return;
    const color = getComputedStyle(containerRef.current).getPropertyValue('--muted').trim();
    chartInstanceRef.current.setOption({ ...option, textStyle: { fontFamily: 'Segoe UI, sans-serif', color }, backgroundColor: 'transparent' }, { notMerge: true });
    chartInstanceRef.current.setOption({ xAxis: { axisLabel: { color }, nameTextStyle: { color } }, yAxis: { axisLabel: { color }, nameTextStyle: { color } }, legend: { textStyle: { color } } });
  }, [option]);
  const download = () => {
    const url = chartInstanceRef.current?.getDataURL({ type: 'svg' }); if (!url)
      return; const downloadLink = document.createElement('a'); downloadLink.href = url; downloadLink.download = `${title.toLowerCase().replace(/[^a-z0-9]+/g, '-')}.svg`; downloadLink.click();
  };
  return <section className="panel padded chart-panel">
    <div className="section-title">
      <h2>{title}</h2>
      <button
        className="icon-button"
        aria-label={`Export ${title} as SVG`}
        onClick={download}><Download size={17} /></button>
    </div>
    <div
      className="chart"
      ref={containerRef}
      role="img"
      aria-label={`${title}. Numerical values are available in the adjacent table.`} />
  </section>;
}

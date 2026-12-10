function explorer(formId, chartId, build) {
  const form = document.getElementById(formId);
  const chart = document.getElementById(chartId);
  let revision = 0;
  async function draw() {
    const current = ++revision;
    const params = new URLSearchParams(new FormData(form));
    if (form.elements.fresh) params.set('include_fresh', form.elements.fresh.checked ? '1' : '0');
    try {
      const response = await fetch(form.dataset.url + '?' + params);
      if (!response.ok) throw new Error('Filter request failed');
      const data = await response.json();
      if (current !== revision) return;
      const [traces, layout] = build(data, params);
      if (!traces.some(trace => trace.x.length)) {
        Plotly.purge(chart);
        chart.textContent = 'No observations match these filters.';
        return;
      }
      chart.textContent = '';
      await Plotly.newPlot(chart, traces, {margin:{t:30,b:90}, legend:{orientation:'h',y:-0.25}, ...layout}, {responsive:true,displaylogo:false});
    } catch {
      if (current === revision) chart.textContent = 'Chart unavailable. Check your connection and try again.';
    }
  }
  form.addEventListener('submit', event => event.preventDefault());
  form.addEventListener('change', draw);
  draw();
}
explorer('trajectory-controls','price-series-chart',(data,params) => {
  const metric=params.get('metric'), product=params.get('product');
  const groups=product==='All' ? data.series : {[product]:data};
  const traces=[];
  for (const [name,rows] of Object.entries(groups)) {
    for (const field of metric==='prices' ? ['retail_mid','wholesale_mid'] : [metric]) {
      const x=[], y=[];
      rows.dates.forEach((day,i) => {
        if (i && Date.parse(day)-Date.parse(rows.dates[i-1])>86400000) { x.push(day); y.push(null); }
        x.push(day); y.push(rows[field][i]);
      });
      traces.push({x,y,name:name+' '+field.replace('_',' '),mode:'lines+markers',marker:{size:3}});
    }
  }
  return [traces,{xaxis:{title:'Observation date'},yaxis:{title:metric==='markup_pct'?'Markup (%)':'BDT/kg'}}];
});
explorer('season-controls','seasonal-markup-chart',({results}) => {
  const x=results.map(row=>row.product_name);
  const traces=[['avg_retail_mid','Retail midpoint','y'],['avg_markup_bdt','Markup','y'],['avg_markup_pct','Markup (%)','y2']].map(([field,name,yaxis],i)=>({
    type:'bar',x,y:results.map(row=>row[field]),name,yaxis,offsetgroup:String(i)
  }));
  return [traces,{barmode:'group',yaxis:{title:'BDT/kg',rangemode:'tozero'},yaxis2:{title:'Markup (%)',overlaying:'y',side:'right',rangemode:'tozero'}}];
});
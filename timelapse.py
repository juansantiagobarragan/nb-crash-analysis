"""Time-lapse crash map: plays crashes hour by hour, midnight to 11pm."""
import json

import folium
from branca.element import MacroElement, Template

SERIOUS = ["Suspected Serious Injury (A)", "Fatal Injury (K)"]


class _TimeLapseControl(MacroElement):
    """Adds the play button, hour slider, clock and 24-hour bar strip to a folium map."""

    _template = Template("""
{% macro header(this, kwargs) %}
<style>
  .tl-box { background: rgba(255,255,255,0.95); padding: 12px 14px 10px; width: 300px;
            font-family: Inter, -apple-system, "Segoe UI", sans-serif; color: #262B40;
            box-shadow: 0 2px 10px rgba(38,43,64,0.18); border: 1px solid #C9D8F0; }
  .tl-top { display: flex; align-items: center; gap: 10px; }
  .tl-btn { width: 38px; height: 38px; border: none; background: #0474C4; color: #fff;
            font-size: 16px; cursor: pointer; flex: none; }
  .tl-btn:hover { background: #06457F; }
  .tl-clock { font-size: 26px; font-weight: 700; line-height: 1; min-width: 70px; }
  .tl-count { font-size: 13px; color: #5379AE; line-height: 1.3; }
  .tl-count b { color: #262B40; }
  .tl-bars { display: flex; align-items: flex-end; gap: 2px; height: 40px; margin: 12px 0 4px; cursor: pointer; }
  .tl-bar { flex: 1; background: #C9D8F0; min-height: 2px; transition: background 0.2s; }
  .tl-bar.on { background: #0474C4; }
  .tl-axis { display: flex; justify-content: space-between; font-size: 10px; color: #5379AE; }
  .tl-key { margin-top: 8px; font-size: 11px; color: #5379AE; display: flex; gap: 12px; }
  .tl-dot { display: inline-block; width: 9px; height: 9px; border-radius: 50%; margin-right: 4px;
            vertical-align: -1px; border: 1px solid #fff; }
  @keyframes tl-pop { from { opacity: 0; } to { opacity: 1; } }
  .tl-new { animation: tl-pop 0.35s ease-out; }
</style>
{% endmacro %}

{% macro script(this, kwargs) %}
(function() {
  var map = {{ this._parent.get_name() }};
  var pts = {{ this.points_json }};      // [lat, lng, hour, serious(0/1)]
  var counts = {{ this.counts_json }};   // crashes per hour, 0..23
  var maxCount = Math.max.apply(null, counts.concat([1]));
  var hour = {{ this.start_hour }};
  var timer = null;

  var trail = L.layerGroup().addTo(map);
  var current = L.layerGroup().addTo(map);

  function label(h) {
    if (h === 0) return "12am";
    if (h === 12) return "12pm";
    return h < 12 ? h + "am" : (h - 12) + "pm";
  }

  var Box = L.Control.extend({
    options: { position: "bottomleft" },
    onAdd: function() {
      var div = L.DomUtil.create("div", "tl-box");
      var bars = "";
      for (var i = 0; i < 24; i++) {
        bars += '<div class="tl-bar" data-h="' + i + '" title="' + label(i) + ': ' + counts[i] +
                ' crashes" style="height:' + Math.max(4, 100 * counts[i] / maxCount) + '%"></div>';
      }
      div.innerHTML =
        '<div class="tl-top"><button class="tl-btn" title="Play / pause">&#9654;</button>' +
        '<div class="tl-clock"></div><div class="tl-count"></div></div>' +
        '<div class="tl-bars">' + bars + '</div>' +
        '<div class="tl-axis"><span>12am</span><span>6am</span><span>12pm</span><span>6pm</span><span>11pm</span></div>' +
        '<div class="tl-key"><span><span class="tl-dot" style="background:#0474C4"></span>Crash</span>' +
        '<span><span class="tl-dot" style="background:#b13e53"></span>Serious or fatal</span>' +
        '<span><span class="tl-dot" style="background:#A8C4EC"></span>Previous hour</span></div>';
      L.DomEvent.disableClickPropagation(div);
      L.DomEvent.disableScrollPropagation(div);
      return div;
    }
  });
  var box = new Box().addTo(map);
  var el = box.getContainer();
  var btn = el.querySelector(".tl-btn");
  var clock = el.querySelector(".tl-clock");
  var countEl = el.querySelector(".tl-count");
  var barEls = el.querySelectorAll(".tl-bar");

  function draw(h) {
    hour = h;
    trail.clearLayers();
    current.clearLayers();
    var prev = (h + 23) % 24;
    pts.forEach(function(p) {
      if (p[2] === prev) {
        L.circleMarker([p[0], p[1]], { radius: 4, stroke: false, fillColor: "#A8C4EC",
                                       fillOpacity: 0.55, interactive: false }).addTo(trail);
      }
    });
    pts.forEach(function(p) {
      if (p[2] === h) {
        L.circleMarker([p[0], p[1]], { radius: p[3] ? 7 : 5.5, color: "#ffffff", weight: 1,
                                       fillColor: p[3] ? "#b13e53" : "#0474C4", fillOpacity: 0.95,
                                       className: "tl-new", interactive: false }).addTo(current);
      }
    });
    clock.textContent = label(h);
    countEl.innerHTML = "<b>" + counts[h] + "</b> crash" + (counts[h] === 1 ? "" : "es") + "<br>in this hour";
    barEls.forEach(function(b, i) { b.classList.toggle("on", i === h); });
  }

  function stop() { clearInterval(timer); timer = null; btn.innerHTML = "&#9654;"; }
  function play() {
    btn.innerHTML = "&#10074;&#10074;";
    timer = setInterval(function() { draw((hour + 1) % 24); }, {{ this.speed_ms }});
  }
  btn.addEventListener("click", function() { timer ? stop() : play(); });
  barEls.forEach(function(b) {
    b.addEventListener("click", function() { stop(); draw(parseInt(b.getAttribute("data-h"), 10)); });
  });

  draw(hour);
})();
{% endmacro %}
""")

    def __init__(self, points, counts, start_hour=0, speed_ms=900):
        super().__init__()
        self._name = "TimeLapseControl"
        self.points_json = json.dumps(points)
        self.counts_json = json.dumps(counts)
        self.start_hour = int(start_hour)
        self.speed_ms = int(speed_ms)


def timelapse_map(f, base_tiles, label_tiles):
    """Returns the HTML for a folium map that plays the filtered crashes hour by hour."""
    d = f.dropna(subset=["latitude", "longitude", "hour"])
    points = [[round(float(r.latitude), 5), round(float(r.longitude), 5), int(r.hour),
               int(r.sev in SERIOUS)]
              for r in d.rename(columns={"Highest Injury Severity Rating": "sev"}).itertuples()]
    counts = d["hour"].astype(int).value_counts().reindex(range(24), fill_value=0).tolist()

    m = folium.Map(location=[40.492, -74.445], zoom_start=14, tiles=base_tiles, attr="Esri")
    folium.TileLayer(label_tiles, attr="Esri", overlay=True, control=False).add_to(m)
    _TimeLapseControl(points, counts, start_hour=0).add_to(m)
    return m.get_root().render()

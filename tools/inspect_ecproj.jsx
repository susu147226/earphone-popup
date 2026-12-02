// Dump EffectCraft project structure for template analysis.
function v(p) {
  try { return JSON.stringify(p.value); } catch (e) { return "?"; }
}
function dump() {
  var p = app.project;
  writeLn("ITEMS " + p.numItems);
  for (var i = 1; i <= p.numItems; i++) {
    var it = p.item(i);
    writeLn("ITEM " + i + " [" + it.typeName + "] " + it.name + (it.parentFolder ? " parent=" + it.parentFolder.name : ""));
    if (it.typeName === "Composition") {
      writeLn("  COMP size=" + it.width + "x" + it.height + " fps=" + it.frameRate + " dur=" + it.duration + " bg=" + JSON.stringify(it.bgColor));
      for (var j = 1; j <= it.numLayers; j++) {
        var L = it.layer(j);
        writeLn("  L" + j + " [" + L.typeName + "] " + L.name + " in=" + L.inPoint + " out=" + L.outPoint + " start=" + L.startTime);
        if (L.source) writeLn("     src=[" + L.source.typeName + "] " + L.source.name);
        try { writeLn("     matte=" + L.trackMatteType); } catch (e) {}
        try {
          var t = L.transform;
          writeLn("     anchor=" + v(t.anchorPoint) + " pos=" + v(t.position) + " scale=" + v(t.scale) + " rot=" + v(t.rotation) + " opa=" + v(t.opacity));
        } catch (e) {}
        try {
          if (L.numMasks > 0) {
            for (var m = 1; m <= L.numMasks; m++) {
              var mk = L.mask(m);
              writeLn("     mask " + m + " " + mk.name + " mode=" + mk.maskMode + " inverted=" + mk.inverted);
              try {
                var sh = mk.property("ADBE Mask Shape").value;
                writeLn("       shape closed=" + sh.closed + " vertices=" + JSON.stringify(sh.vertices) + " in=" + JSON.stringify(sh.inTangents) + " out=" + JSON.stringify(sh.outTangents));
              } catch (e) { writeLn("       shape error " + e); }
            }
          }
        } catch (e) {}
        try {
          var fx = L.property("ADBE Effect Parade");
          if (fx && fx.numProperties > 0) {
            for (var k = 1; k <= fx.numProperties; k++) {
              var f = fx.property(k);
              writeLn("     fx " + k + " " + f.name + " enabled=" + f.enabled);
              for (var q = 1; q <= f.numProperties; q++) {
                var fp = f.property(q);
                try { writeLn("        " + fp.name + " = " + v(fp)); } catch (e) {}
              }
            }
          }
        } catch (e) {}
      }
    }
  }
}
dump();

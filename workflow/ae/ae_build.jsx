// AE-side builder. Values are injected by build_ae.py replacing __JOB__.
var JOB = __JOB__;

var logFile = new File(JOB.logPath);
function log(msg) {
  try {
    logFile.open("a");
    logFile.encoding = "UTF-8";
    logFile.writeln(msg);
    logFile.close();
  } catch (e) {}
}
function esc(s) {
  return String(s).replace(/\\/g, "\\\\").replace(/"/g, '\\"')
    .replace(/\r/g, "").replace(/\n/g, "\\n");
}
function writeStatus(ok, err, comp) {
  try {
    var f = new File(JOB.statusPath);
    f.open("w");
    f.encoding = "UTF-8";
    f.write('{"ok":' + (ok ? "true" : "false") + ',"error":"' + esc(err) +
            '","comp":"' + esc(comp || "") + '"}');
    f.close();
  } catch (e) {}
}
function fail(msg) {
  log("ERROR: " + msg);
  writeStatus(false, msg);
  try { app.endSuppressDialogs(false); } catch (e) {}
  try { app.quit(); } catch (e) {}
}

function findComp(name) {
  for (var i = 1; i <= app.project.numItems; i++) {
    var it = app.project.item(i);
    if (it instanceof CompItem && it.name === name) return it;
  }
  return null;
}
function findRenderComp(name) {
  if (name) return findComp(name);
  var best = null;
  for (var i = 1; i <= app.project.numItems; i++) {
    var it = app.project.item(i);
    if (it instanceof CompItem && (!best || it.width > best.width)) best = it;
  }
  return best;
}
function inArray(arr, v) {
  for (var i = 0; i < arr.length; i++) if (arr[i] === v) return true;
  return false;
}
function isSequenceItem(item) {
  try {
    if (!(item instanceof FootageItem)) return false;
    var ms = item.mainSource;
    if (!ms || !ms.file || ms.isStill) return false;
    var ext = ms.file.name.split(".").pop().toLowerCase();
    return inArray(["png", "jpg", "jpeg", "tga", "tif", "tiff", "exr", "dpx", "psd"], ext);
  } catch (e) { return false; }
}
function hasEffect(layer, name) {
  try {
    var fx = layer.property("ADBE Effect Parade");
    for (var k = 1; k <= fx.numProperties; k++) {
      if (fx.properties[k].name === name) return true;
    }
  } catch (e) {}
  return false;
}
function extendLayer(layer, duration) {
  layer.startTime = 0;
  layer.inPoint = 0;
  layer.outPoint = duration;
}
function loopLayer(layer) {
  try {
    layer.timeRemapEnabled = true;
    var tr = layer.property("ADBE Time Remapping");
    tr.setValueAtTime(0, 0);
    tr.setValueAtTime(layer.source.duration, layer.source.duration);
    tr.expression = "loopOut('cycle')";
  } catch (e) { log("loop failed: " + e); }
}
function fitLayer(layer, sw, sh, mode, cardW, cardH, cx, cy) {
  if (!sw || !sh) throw new Error("bad source size");
  var k = mode === "contain"
    ? Math.min(cardW / sw, cardH / sh)
    : Math.max(cardW / sw, cardH / sh);
  layer.transform.anchorPoint.setValue([sw / 2, sh / 2]);
  layer.transform.scale.setValue([k * 100, k * 100]);
  layer.transform.position.setValue([cx, cy]);
  return k;
}
function importMedia(path, sequence) {
  var io = new ImportOptions(new File(path));
  io.sequence = !!sequence;
  io.forceAlphabetical = true;
  return app.project.importFile(io);
}
function collectFiles(folder, out) {
  var items = folder.getFiles();
  for (var i = 0; i < items.length; i++) {
    var f = items[i];
    if (f instanceof Folder) collectFiles(f, out);
    else out.push(f);
  }
}
function escapeRegExp(s) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}
function runPattern(name) {
  var m = name.match(/^(.*?)(\d+)(\D*)$/);
  if (m) {
    return new RegExp("^" + escapeRegExp(m[1]) + "\\d+" + escapeRegExp(m[3]) + "$");
  }
  return new RegExp("^" + escapeRegExp(name) + "$");
}

function isMissing(item) {
  try {
    if (item.footageMissing) return true;
    var f = item.mainSource && item.mainSource.file;
    return !f || !f.exists;
  } catch (e) { return true; }
}
function checkMissing() {
  var miss = [];
  for (var i = 1; i <= app.project.numItems; i++) {
    var it = app.project.item(i);
    if (it instanceof FootageItem && isMissing(it)) {
      var nm = it.name;
      try { if (it.mainSource && it.mainSource.file) nm = it.mainSource.file.name; } catch (e) {}
      miss.push(nm);
    }
  }
  if (miss.length) throw new Error("缺失素材: " + miss.join(", "));
}

function relinkMissing(root) {
  if (!root) return;
  var rf = new Folder(root);
  if (!rf.exists) { log("relink folder missing: " + root); return; }
  var files = [];
  collectFiles(rf, files);
  var byName = {};
  for (var i = 0; i < files.length; i++) byName[files[i].name] = files[i];
  log("relink candidates=" + files.length);
  for (var j = 1; j <= app.project.numItems; j++) {
    var it = app.project.item(j);
    if (!(it instanceof FootageItem)) continue;
    var f = null;
    try { f = it.mainSource && it.mainSource.file; } catch (e) {}
    var missing = false;
    try { missing = it.footageMissing || !f || !f.exists; } catch (e) { missing = true; }
    if (!missing || !f) continue;
    var m = byName[f.name];
    if (!m) { log("still missing: " + f.name); continue; }
    try {
      if (isSequenceItem(it)) it.replaceWithSequence(m, true);
      else it.replace(m);
      log("relinked: " + f.name);
    } catch (e) { log("relink failed " + f.name + ": " + e); }
  }
}

function buildLayers() {
  var inner = findComp(JOB.innerComp);
  if (!inner) throw new Error("inner comp not found: " + JOB.innerComp);
  var bgLayer = null;
  for (var i = 1; i <= inner.numLayers; i++) {
    var l = inner.layer(i);
    if (l.source && l.source instanceof FootageItem) { bgLayer = l; break; }
  }
  if (!bgLayer) throw new Error("bg layer not found in inner comp");
  var bgItem = importMedia(JOB.bgMedia, JOB.bgSequence);
  bgLayer.replaceSource(bgItem, false);
  try { bgItem.name = "背景素材"; bgLayer.name = "背景"; } catch (e) {}
  fitLayer(bgLayer, bgItem.width, bgItem.height, JOB.fit,
           JOB.card.w, JOB.card.h, JOB.card.cx, JOB.card.cy);
  extendLayer(bgLayer, inner.duration);

  if (JOB.animMedia) {
    var animItem = importMedia(JOB.animMedia, JOB.animSequence);
    bgLayer.replaceSource(bgItem, false);
    try { bgLayer.name = "背景"; } catch (e) {}
    fitLayer(bgLayer, bgItem.width, bgItem.height, "cover",
             JOB.card.w, JOB.card.h, JOB.card.cx, JOB.card.cy);
    extendLayer(bgLayer, inner.duration);
    if (bgItem.duration < inner.duration - 0.02) loopLayer(bgLayer);

    var matteLayer = null;
    for (var m = 1; m <= inner.numLayers; m++) {
      if (inner.layer(m).name === JOB.matteLayer) { matteLayer = inner.layer(m); break; }
    }
    if (!matteLayer) throw new Error("matte layer not found: " + JOB.matteLayer);
    var matteCopy = matteLayer.duplicate();
    try { matteCopy.name = "动画遮罩"; } catch (e) {}

    var alayer = inner.layers.add(animItem);
    alayer.moveAfter(matteCopy);
    alayer.trackMatteType = TrackMatteType.ALPHA;
    try { alayer.name = "动画"; } catch (e) {}
    fitLayer(alayer, animItem.width, animItem.height, JOB.animFit,
             JOB.card.w, JOB.card.h, JOB.card.cx, JOB.card.cy);
    extendLayer(alayer, inner.duration);
    if (animItem.duration < inner.duration - 0.02) loopLayer(alayer);
    inner.frameRate = JOB.fps;
  }
  inner.frameRate = JOB.fps;
  log("build layers done");
}

function setQuality() {
  var n = 0, fxCount = 0;
  for (var i = 1; i <= app.project.numItems; i++) {
    var it = app.project.item(i);
    if (!(it instanceof CompItem)) continue;
    for (var j = 1; j <= it.numLayers; j++) {
      var l = it.layer(j);
      try {
        l.quality = LayerQuality.BEST;
        l.samplingQuality = LayerSamplingQuality.BICUBIC;
        n++;
      } catch (e) {}
      if (JOB.sharpen && l.source && isSequenceItem(l.source) &&
          !hasEffect(l, "Unsharp Mask")) {
        try {
          var fx = l.property("ADBE Effect Parade");
          var e = fx.addProperty("ADBE Unsharp Mask");
          e.property("Amount").setValue(JOB.sharpenAmount);
          e.property("Radius").setValue(JOB.sharpenRadius);
          fxCount++;
        } catch (err) { log("sharpen failed: " + err); }
      }
    }
  }
  log("quality set=" + n + " sharpen=" + fxCount);
}

function collectAssets() {
  var assets = new Folder(JOB.assetsDir);
  if (!assets.exists) assets.create();
  var copied = {};
  var used = {};
  for (var i = 1; i <= app.project.numItems; i++) {
    var it = app.project.item(i);
    if (!(it instanceof FootageItem)) continue;
    var f = null;
    try { f = it.mainSource && it.mainSource.file; } catch (e) {}
    if (!f || !f.exists) continue;
    if (isSequenceItem(it)) {
      var key = f.fsName;
      if (!copied[key]) {
        var seqDir = new Folder(assets.fsName + "/seq_" + it.id);
        if (!seqDir.exists) seqDir.create();
        var pat = runPattern(f.name);
        var siblings = f.parent.getFiles();
        var first = null;
        for (var s = 0; s < siblings.length; s++) {
          var sf = siblings[s];
          if (sf instanceof File && pat.test(sf.name)) {
            var dst = new File(seqDir.fsName + "/" + sf.name);
            if (dst.exists) dst.remove();
            sf.copy(dst);
            if (!first) first = dst;
          }
        }
        copied[key] = first ? first.fsName : "";
      }
      if (copied[key]) {
        try { it.replaceWithSequence(new File(copied[key]), true); } catch (e) {
          log("seq replace failed: " + e);
        }
      }
    } else {
      var key2 = f.fsName;
      if (!copied[key2]) {
        var name = f.name;
        if (used[name]) {
          var dot = name.lastIndexOf(".");
          name = name.substring(0, dot) + "_" + it.id + name.substring(dot);
        }
        used[name] = true;
        var dest = new File(assets.fsName + "/" + name);
        if (dest.exists) dest.remove();
        f.copy(dest);
        copied[key2] = dest.fsName;
      }
      if (copied[key2]) {
        try { it.replace(new File(copied[key2])); } catch (e) {
          log("replace failed: " + e);
        }
      }
    }
  }
  log("assets collected: " + JOB.assetsDir);
}

function main() {
  app.beginSuppressDialogs();
  var proj = app.open(new File(JOB.projectIn));
  if (!proj) throw new Error("cannot open project: " + JOB.projectIn);
  log("opened: " + JOB.projectIn);
  if (JOB.mode === "project" && JOB.relink) relinkMissing(JOB.relink);
  if (JOB.mode === "project") checkMissing();
  if (JOB.mode === "build") buildLayers();
  setQuality();

  var rc = findRenderComp(JOB.comp);
  if (!rc) throw new Error("render comp not found");
  rc.duration = JOB.duration;
  rc.frameRate = JOB.fps;
  rc.workAreaStart = 0;
  rc.workAreaDuration = JOB.duration;
  log("render comp: " + rc.name);

  collectAssets();
  app.project.save(new File(JOB.outAep));
  log("saved: " + JOB.outAep);
  writeStatus(true, "", rc.name);
  app.endSuppressDialogs(false);
  app.quit();
}

try {
  main();
} catch (e) {
  fail(e.toString());
}

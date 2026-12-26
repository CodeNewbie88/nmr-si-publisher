// Generic JSON-driven MestReNova (-nogui) Stage-3A Formatter.
// STRICT NON-CLIPPING EXECUTION ORDER:
//   Step 1: Cleanly re-import raw 1D (fid) & raw 2D (pdata/1/2rr or ser) to clear gray solvent labels and residual 2D trace gain.
//   Step 2: On 1H & 13C, apply ONLY reference + horzZoom() full-width reset + fitToHeight() (STRICTLY BEFORE setPeaks!).
//   Step 3: Bind ALL 2D external traces (setTrace) + widened traces.horizontal/vertical.size (default 0.20) + 2D phase/ref/zoom/threshold.
//           Supports native Plan B weak-13C trace scaling (trace_c13_scale_peaks) and high-DR 1H anti-clipping anchor (trace_h1_anchor_peak: ppm | [ppm...] | "auto").
//   Step 4: Reorder verified measured pages to front and delete ALL non-whitelisted/old/predicted pages so stray Predicted 13C/1H pages never leak into SI PDF.
//   Step 5: ONLY AFTER ALL 2D setTrace bindings are complete, apply 1D setPeaks, setIntegrals, axes.margin.mm, non-destructive headroom, vertZoom, and solvent text labels!
// Caller prepends: var JOB_CONFIG_PATH = "C:/.../job.json";
function formatNMRFromConfig() {
    var lines = [];
    function log(s) { lines.push(String(s)); }
    function makeFont(family, size, bold, italic) {
        return { family: family, size: size, bold: !!bold, italic: !!italic, underline: false };
    }
    function readJson(path) {
        var f = new File(path);
        f.open(File.ReadOnly);
        var ts = new TextStream(f);
        var txt = ts.readAll();
        f.close();
        return JSON.parse(txt);
    }

    var cfg = null;
    try {
        cfg = readJson(JOB_CONFIG_PATH);
        var scratch = cfg.paths.scratch_dir.replace(/\\/g, "/");
        var rawDir = (cfg.paths.raw_dir || "").replace(/\\/g, "/");
        var workMnova = scratch + "/work_copy.mnova";
        var outRawMnova = scratch + "/formatted_raw.mnova";
        var nmr = cfg.nmr_processing || {};
        var sty = nmr.style || {};

        var axesFontSz = sty.axes_font_size || 32;
        var peakFontSz = sty.peaks_font_size || 46;
        var intFontSz  = sty.integrals_font_size || 45;
        var solvHtml   = nmr.solvent_html || "DMSO-<i>d</i><sub>6</sub>";
        var defaultTraceH = nmr.trace_h_size !== undefined ? nmr.trace_h_size : 0.20;
        var defaultTraceV = nmr.trace_v_size !== undefined ? nmr.trace_v_size : 0.20;

        function applyCommonStyle(spc, is2D, trH, trV) {
            spc.setProperty("title.visible", false);
            spc.setProperty("legend.show", false);
            spc.setProperty("background.opacity", 0);
            spc.setProperty("curve.color", "#000000");
            spc.setProperty("curve.linewidth", 1.5);
            spc.setProperty("curve.linestyle", "line");
            spc.setProperty("grid.showhorizontal", false);
            spc.setProperty("grid.showvertical", false);
            spc.setProperty("grid.showover", false);
            spc.setProperty("grid.showframe", false);
            spc.setProperty("grid.showtracesframe", false);
            spc.setProperty("axes.color", "#000000");
            spc.setProperty("axes.linewidth", 1.5);
            spc.setProperty("axes.font", makeFont("Arial", axesFontSz, false, false));
            spc.setProperty("axes.horizontal.visible", true);
            spc.setProperty("axes.horizontal.showlabel", true);
            spc.setProperty("axes.horizontal.label", "$d$ ($u$)");
            spc.setProperty("axes.horizontal.units", "ppm");

            if (is2D) {
                var hSz = (trH !== undefined) ? trH : defaultTraceH;
                var vSz = (trV !== undefined) ? trV : defaultTraceV;
                spc.setProperty("axes.vertical.visible", true);
                spc.setProperty("axes.vertical.showlabel", true);
                spc.setProperty("axes.vertical.label", "$d$ ($u$)");
                spc.setProperty("axes.vertical.units", "ppm");
                spc.setProperty("traces.horizontal.visible", true);
                spc.setProperty("traces.vertical.visible", true);
                spc.setProperty("traces.horizontal.size", hSz);
                spc.setProperty("traces.vertical.size", vSz);
                spc.setProperty("traces.same_size", Math.abs(hSz - vSz) < 1e-6);
                spc.setProperty("peaks.show", false);
                spc.setProperty("integrals.show", false);
                spc.setProperty("multiplets.show", false);
            } else {
                spc.setProperty("axes.vertical.visible", false);
                spc.setProperty("axes.vertical.showlabel", false);
                spc.setProperty("traces.horizontal.visible", false);
                spc.setProperty("traces.vertical.visible", false);
            }
        }

        function matchRect(itm, refItm) {
            itm.left = refItm.left;
            itm.top = refItm.top;
            itm.width = refItm.width;
            itm.height = refItm.height;
        }

        function expandHeadroomNonDestructive(spc, offscreenPpm, spikeVal) {
            spc.horzZoom();
            var idx = Math.round(spc.unitsToUnits("ppm", "pt", offscreenPpm, 1));
            var orig = spc.real(idx);
            spc.setReal(idx, spikeVal);
            spc.fitToHeight();
            spc.setReal(idx, orig);
            log("Headroom expanded via off-screen " + offscreenPpm + " ppm; restored exact=" + (spc.real(idx) === orig));
        }

        function setTempCompoundPeaks(spc, ppmList, snapHalfWin) {
            var pks = new Peaks();
            var maxSnapped = 0;
            if (ppmList && ppmList.length > 0) {
                for (var q = 0; q < ppmList.length; q++) {
                    var targetPpm = Number(ppmList[q]);
                    var exactPpm = (snapHalfWin && snapHalfWin > 0)
                        ? findMaxRealPpm(spc, targetPpm - snapHalfWin, targetPpm + snapHalfWin)
                        : targetPpm;
                    var pk = new Peak(exactPpm, spc);
                    pk.type = Peak.Compound;
                    if (pk.intensity > maxSnapped) maxSnapped = pk.intensity;
                    pks.append(pk);
                    log("  trace scale peak " + targetPpm + " -> apex " + exactPpm.toFixed(4) + " ppm (I=" + Math.round(pk.intensity) + ")");
                }
                var floorI = (spc.realMax || 0) * 0.005;
                if (floorI > 0 && maxSnapped < floorI) {
                    log("WARN: Snapped trace scale peaks max intensity (" + Math.round(maxSnapped) + ") < 0.5% of realMax (" + Math.round(spc.realMax) + "); falling back to full-scale un-picked trace to prevent noise blow-up!");
                    pks = new Peaks();
                }
            }
            spc.setPeaks(pks);
            spc.update();
        }

        function findMaxRealPpm(spc, ppmLo, ppmHi) {
            var nPts = spc.count(1);
            var i1 = Math.round(spc.unitsToUnits("ppm", "pt", ppmHi, 1));
            var i2 = Math.round(spc.unitsToUnits("ppm", "pt", ppmLo, 1));
            var lo = Math.max(0, Math.min(i1, i2));
            var hi = Math.min(nPts - 1, Math.max(i1, i2));
            var bestIdx = lo;
            var bestVal = -1e30;
            for (var idx = lo; idx <= hi; idx++) {
                var v = spc.real(idx);
                if (v > bestVal) {
                    bestVal = v;
                    bestIdx = idx;
                }
            }
            return spc.unitsToUnits("pt", "ppm", bestIdx, 1);
        }

        function defaultSolventPpm(solvKey, is13C) {
            var k = String(solvKey || "").toLowerCase();
            var tbl1H  = { "dmso-d6": 2.50, "cdcl3": 7.26, "cd3od": 3.31, "acetone-d6": 2.05, "pyridine-d5": 8.74, "cd3cn": 1.94, "d2o": 4.79, "c6d6": 7.16 };
            var tbl13C = { "dmso-d6": 39.52, "cdcl3": 77.16, "cd3od": 49.00, "acetone-d6": 29.84, "pyridine-d5": 150.35, "cd3cn": 1.32, "c6d6": 128.06 };
            var tbl = is13C ? tbl13C : tbl1H;
            return (tbl[k] !== undefined) ? tbl[k] : null;
        }

        function placeSolventLabel(doc, pg, spc, cfgPage, solvHtml, is13C) {
            if (!cfgPage.solvent_label_xy) return;
            doc.setCurPage(pg);
            var lx = Number(cfgPage.solvent_label_xy[0]);
            var ly = Number(cfgPage.solvent_label_xy[1]);
            var pt = spc.scaleToPage({ x: lx, y: ly });
            var txt = new Text(draw.text(
                "<span style=\"font-family:'Times New Roman'; font-size:13pt; color:#000000;\">" + solvHtml + "</span>",
                true
            ));

            var align = cfgPage.solvent_label_align || "auto";
            var gapMm = (cfgPage.solvent_label_gap_mm !== undefined) ? Number(cfgPage.solvent_label_gap_mm) : 3.0;

            if (align === "auto") {
                var solvPpm = (cfgPage.reference && cfgPage.reference.new_ppm !== undefined)
                    ? Number(cfgPage.reference.new_ppm)
                    : defaultSolventPpm(cfg.solvent, is13C);
                var tol = is13C ? 1.5 : 0.12;
                if (solvPpm !== null && Math.abs(lx - solvPpm) <= tol) {
                    align = "center";
                } else if (solvPpm !== null && lx > solvPpm) {
                    // Placed to the LEFT (higher ppm) of solvent peak -> anchor RIGHT edge so text grows leftward away from peak
                    align = "right";
                } else if (solvPpm !== null && lx < solvPpm) {
                    // Placed to the RIGHT (lower ppm) of solvent peak -> anchor LEFT edge so text grows rightward away from peak
                    align = "left";
                } else {
                    align = is13C ? "right" : "center";
                }
            }

            var dx = 0, dy = 0;
            if (align === "right") {
                dx = (pt.x - gapMm) - (txt.left + txt.width);
                dy = pt.y - txt.top - txt.height / 2.0;
            } else if (align === "left") {
                dx = (pt.x + gapMm) - txt.left;
                dy = pt.y - txt.top - txt.height / 2.0;
            } else {
                dx = pt.x - txt.left - txt.width / 2.0;
                dy = (pt.y - (is13C ? 1.5 : 1.0)) - (txt.top + txt.height);
            }

            txt.translate(dx, dy);
            txt.update();
            log("Placed " + (is13C ? "13C" : "1H") + " solvent label (" + align + ", gap=" + gapMm + "mm) at ppm=" + lx + " -> rect=["
                + txt.left.toFixed(1) + "," + txt.top.toFixed(1) + ","
                + (txt.left + txt.width).toFixed(1) + "," + (txt.top + txt.height).toFixed(1) + "]");
        }

        serialization.open(workMnova);
        var doc = Application.mainWindow.activeDocument;
        if (!doc || !doc.isValid()) throw "Failed to open work_copy.mnova";

        var pagesCfg = nmr.pages || [];
        var oldPagesToDrop = [];
        var orderedFinalPages = [];
        var spcMap = {}; // type -> {page, spc, cfg}

        // === STEP 1: Cleanly re-import raw 1D (fid) & raw 2D (ser/2rr) to clear gray solvent labels AND residual 2D trace gain ===
        for (var i = 0; i < pagesCfg.length; i++) {
            var pc = pagesCfg[i];
            var origPage = doc.page(pc.source_page_index);
            var targetPage = origPage;
            var rawRel = pc.reimport_raw_fid || pc.reimport_raw_2d;
            if (rawRel && rawDir) {
                var fullRaw = rawDir + "/" + rawRel;
                var beforeCnt = doc.pageCount();
                serialization.importFile(fullRaw, "", doc);
                if (doc.pageCount() > beforeCnt) {
                    targetPage = doc.page(doc.pageCount() - 1);
                    matchRect(targetPage.item(0), origPage.item(0));
                    oldPagesToDrop.push(origPage);
                    log("Cleanly re-imported raw data for " + pc.type + ": " + fullRaw);
                } else {
                    log("WARN: Raw re-import did not create page for " + pc.type + " (" + fullRaw + "); falling back to existing page");
                }
            }
            orderedFinalPages.push(targetPage);
            spcMap[pc.type] = { page: targetPage, spc: new NMRSpectrum(targetPage.item(0)), cfg: pc };
        }

        // === STEP 2: Prepare clean 1H & 13C reference + full-width horzZoom() + fitToHeight() STRICTLY BEFORE setPeaks ===
        // Calling setPeaks(compoundOnly) BEFORE setTrace causes MestReNova to scale 2D traces by compound max and clip solvent peaks 2-3x!
        if (spcMap["1H"]) {
            var hObj = spcMap["1H"], s1H = hObj.spc, c1H = hObj.cfg;
            if (c1H.reference) s1H.reference(1, c1H.reference.old_ppm, c1H.reference.new_ppm, false, 0);
            applyCommonStyle(s1H, false);
            s1H.setProperty("multiplets.show", false);
            s1H.setProperty("multiplets.integral.curve.show", false);
            s1H.setProperty("multiplets.integral.label.show", false);
            s1H.horzZoom();
            s1H.fitToHeight();
            s1H.update();
            hObj.page.update();
            log("1H pre-trace prep complete (NO peaks set yet); realMax=" + s1H.realMax);
        }

        if (spcMap["13C"]) {
            var cObj = spcMap["13C"], s13C = cObj.spc, c13C = cObj.cfg;
            if (c13C.reference) s13C.reference(1, c13C.reference.old_ppm, c13C.reference.new_ppm, false, 0);
            applyCommonStyle(s13C, false);
            s13C.setProperty("integrals.show", false);
            s13C.setProperty("multiplets.show", false);
            s13C.horzZoom();
            s13C.fitToHeight();
            s13C.update();
            cObj.page.update();
            log("13C pre-trace prep complete (NO peaks set yet); realMax=" + s13C.realMax);
        }

        // === STEP 3: Bind ALL 2D external traces FIRST, then apply 2D phase, referencing, zoom, and thresholds ===
        var twoDTypes = ["COSY", "HSQC", "HMBC", "NOESY", "ROESY"];
        for (var t = 0; t < twoDTypes.length; t++) {
            var tp = twoDTypes[t];
            if (!spcMap[tp]) continue;
            var obj2 = spcMap[tp], s2 = obj2.spc, c2 = obj2.cfg;

            if (c2.phase) {
                var pr = s2.proc;
                if (c2.phase.f1_ph0_deg !== undefined) {
                    pr.setParameter("PC[1].Method", "Manual");
                    pr.setParameter("PC[1].Ph0", c2.phase.f1_ph0_deg * Math.PI / 180.0);
                    pr.setParameter("PC[1].Ph1", (c2.phase.f1_ph1_deg || 0) * Math.PI / 180.0);
                }
                if (c2.phase.f2_ph0_rad !== undefined) {
                    pr.setParameter("PC[2].Method", "Manual");
                    pr.setParameter("PC[2].Ph0", c2.phase.f2_ph0_rad);
                    pr.setParameter("PC[2].Ph1", (c2.phase.f2_ph1_deg || 0) * Math.PI / 180.0);
                }
                s2.process(pr);
            }
            if (c2.reference_f2) s2.reference(2, c2.reference_f2.old_ppm, c2.reference_f2.new_ppm, false, 0);
            if (c2.reference_f1) s2.reference(1, c2.reference_f1.old_ppm, c2.reference_f1.new_ppm, false, 0);

            applyCommonStyle(s2, true, c2.trace_h_size, c2.trace_v_size);
            s2.setProperty("palette", "Red-Blue (Monochrome)");
            s2.setProperty("contours.linewidth", 1.2);
            s2.setProperty("contours.positivenumber", c2.pos_contours || 10);
            s2.setProperty("contours.negativenumber", c2.neg_contours !== undefined ? c2.neg_contours : ((tp === "HSQC" || tp === "NOESY" || tp === "ROESY") ? 10 : 0));
            s2.setProperty("contours.scaling", c2.scaling || (tp === "HSQC" ? 1.3 : 1.6));
            if (c2.threshold !== undefined) s2.threshold = c2.threshold;

            // Configure optional 1H anti-clipping anchor peak before binding 1H external trace(s)
            if (spcMap["1H"]) {
                var s1HRef = spcMap["1H"].spc;
                var h1Anchor = (c2.trace_h1_anchor_peak !== undefined) ? c2.trace_h1_anchor_peak : nmr.trace_h1_anchor_peak;
                if (typeof h1Anchor === "number") {
                    setTempCompoundPeaks(s1HRef, [h1Anchor], 0.08);
                    log("Anchored 1H external trace for " + tp + " at peak " + h1Anchor + " ppm");
                } else if (h1Anchor === "auto") {
                    var zf2Min = Math.min(c2.zoom_f2[0], c2.zoom_f2[1]);
                    var zf2Max = Math.max(c2.zoom_f2[0], c2.zoom_f2[1]);
                    var autoPpm = findMaxRealPpm(s1HRef, zf2Min, zf2Max);
                    setTempCompoundPeaks(s1HRef, [autoPpm], 0);
                    log("Auto-anchored 1H external trace for " + tp + " at max peak " + autoPpm.toFixed(3) + " ppm");
                } else if (h1Anchor && h1Anchor.length > 0) {
                    setTempCompoundPeaks(s1HRef, h1Anchor, 0.08);
                    log("Anchored 1H external trace for " + tp + " at peaks [" + h1Anchor.join(", ") + "]");
                } else {
                    setTempCompoundPeaks(s1HRef, [], 0);
                }
                s2.setTrace(s1HRef, true);
            }

            if (tp === "COSY" || tp === "NOESY" || tp === "ROESY") {
                if (spcMap["1H"]) s2.setTrace(spcMap["1H"].spc, false);
            } else if (spcMap["13C"]) {
                var s13CRef = spcMap["13C"].spc;
                var c13Scale = (c2.trace_c13_scale_peaks !== undefined) ? c2.trace_c13_scale_peaks : nmr.trace_c13_scale_peaks;
                if (c13Scale && c13Scale.length > 0) {
                    // Plan B native weak-13C boost: snap to exact peak apex (+/-0.35 ppm) before setTrace(spc13C, false); full peak list restored in Step 5
                    setTempCompoundPeaks(s13CRef, c13Scale, 0.35);
                    log("Scaled 13C external trace for " + tp + " using target peak(s): [" + c13Scale.join(", ") + "]");
                } else {
                    // Plan A linear zero-clipping baseline: bind completely un-picked full-scale 13C
                    setTempCompoundPeaks(s13CRef, [], 0);
                }
                s2.setTrace(s13CRef, false);
            }
            s2.zoom(c2.zoom_f2[0], c2.zoom_f2[1], c2.zoom_f1[0], c2.zoom_f1[1], "ppm", "ppm");
            s2.update();
            obj2.page.update();
            log("Bound 2D traces & configured " + tp + " (trH=" + s2.getProperty("traces.horizontal.size") + ", trV=" + s2.getProperty("traces.vertical.size") + ")");
        }

        // === STEP 4: Reorder verified measured pages to front and delete ALL non-whitelisted/old/predicted pages ===
        if (orderedFinalPages.length > 0) {
            doc.movePages(0, orderedFinalPages);
            var keepCount = orderedFinalPages.length;
            var strayPages = [];
            for (var pi = keepCount; pi < doc.pageCount(); pi++) {
                var extraPg = doc.page(pi);
                strayPages.push(extraPg);
                log("Dropping non-final page [" + pi + "]: " + extraPg.title);
            }
            if (strayPages.length > 0) {
                doc.deletePages(strayPages);
            }
            log("Step 4 page cleanup complete: retained " + doc.pageCount() + " measured pages (dropped " + strayPages.length + ").");
        }

        // === STEP 5: NOW apply 1D peaks, integrals, axes.margin.mm, non-destructive headroom, vertZoom, and solvent labels ===
        if (spcMap["1H"]) {
            var p1H = spcMap["1H"].page, s1H = new NMRSpectrum(p1H.item(0)), c1H = spcMap["1H"].cfg;
            var pks1H = new Peaks();
            if (c1H.peaks && c1H.peaks.length > 0) {
                for (var k = 0; k < c1H.peaks.length; k++) {
                    var pk = new Peak(c1H.peaks[k], s1H);
                    pk.type = Peak.Compound;
                    pks1H.append(pk);
                }
            }
            s1H.setPeaks(pks1H);
            s1H.setProperty("peaks.show", true);
            s1H.setProperty("peaks.color", "#000000");
            s1H.setProperty("peaks.font", makeFont("Arial", peakFontSz, false, false));
            s1H.setProperty("peaks.decimals", 2);
            s1H.setProperty("peaks.position", "Top");
            s1H.setProperty("peaks.pointer", "Line");
            s1H.setProperty("peaks.showtick", true);
            s1H.setProperty("peaks.linewidth", 1.2);
            s1H.setProperty("peaks.units", "ppm");

            if (c1H.integrals && c1H.integrals.length > 0) {
                var ints1H = new Integrals();
                var refIdx = c1H.integral_norm_index || 0;
                var refH = c1H.integral_norm_protons || 1.0;
                var refVal = 1.0;
                for (var k = 0; k < c1H.integrals.length; k++) {
                    var reg = c1H.integrals[k];
                    var ig = new Integral(s1H, new SpectrumRegion(reg[0], reg[1]), false);
                    if (k === refIdx) refVal = ig.integralValue();
                    ints1H.append(ig);
                }
                ints1H.normValue = refVal / refH;
                s1H.setIntegrals(ints1H);
            }
            s1H.setProperty("integrals.show", true);
            s1H.setProperty("integrals.curve.show", false);
            s1H.setProperty("integrals.label.show", true);
            s1H.setProperty("integrals.label.color", "#000000");
            s1H.setProperty("integrals.label.font", makeFont("Arial", intFontSz, false, false));
            s1H.setProperty("integrals.label.decimals", 2);
            s1H.setProperty("integrals.label.position", "Segment");
            s1H.setProperty("integrals.label.margin", c1H.integral_label_margin !== undefined ? c1H.integral_label_margin : 2);
            s1H.setProperty("integrals.curve.color", "#000000");
            s1H.setProperty("integrals.curve.linewidth", 1.2);
            s1H.setProperty("axes.margin.mm", c1H.axes_margin_mm !== undefined ? c1H.axes_margin_mm : 5.5);

            if (c1H.headroom_spike && c1H.zoom_y) {
                expandHeadroomNonDestructive(s1H, c1H.offscreen_ppm || -3.2, c1H.headroom_spike);
                s1H.horzZoom(c1H.zoom_x[0], c1H.zoom_x[1], "ppm");
                s1H.vertZoom(c1H.zoom_y[0], c1H.zoom_y[1]);
            } else {
                s1H.horzZoom(c1H.zoom_x[0], c1H.zoom_x[1], "ppm");
            }
            s1H.update();

            if (c1H.solvent_label_xy) {
                placeSolventLabel(doc, p1H, s1H, c1H, solvHtml, false);
            }
            p1H.title = c1H.title || ("1H NMR (" + cfg.h1_mhz + " MHz, " + cfg.solvent + ")");
            p1H.update();
        }

        if (spcMap["13C"]) {
            var p13C = spcMap["13C"].page, s13C = new NMRSpectrum(p13C.item(0)), c13C = spcMap["13C"].cfg;
            var pks13C = new Peaks();
            if (c13C.peaks && c13C.peaks.length > 0) {
                for (var k = 0; k < c13C.peaks.length; k++) {
                    var pk = new Peak(c13C.peaks[k], s13C);
                    pk.type = Peak.Compound;
                    pks13C.append(pk);
                }
            }
            s13C.setPeaks(pks13C);
            s13C.setProperty("peaks.show", true);
            s13C.setProperty("peaks.color", "#000000");
            s13C.setProperty("peaks.font", makeFont("Arial", peakFontSz, false, false));
            s13C.setProperty("peaks.decimals", 1);
            s13C.setProperty("peaks.position", "Top");
            s13C.setProperty("peaks.pointer", "Line");
            s13C.setProperty("peaks.showtick", true);
            s13C.setProperty("peaks.linewidth", 1.2);
            s13C.setProperty("peaks.units", "ppm");
            s13C.setProperty("axes.margin.mm", c13C.axes_margin_mm !== undefined ? c13C.axes_margin_mm : 3.0);

            if (c13C.headroom_spike && c13C.zoom_y) {
                expandHeadroomNonDestructive(s13C, c13C.offscreen_ppm || -18.0, c13C.headroom_spike);
                s13C.horzZoom(c13C.zoom_x[0], c13C.zoom_x[1], "ppm");
                s13C.vertZoom(c13C.zoom_y[0], c13C.zoom_y[1]);
            } else {
                s13C.horzZoom(c13C.zoom_x[0], c13C.zoom_x[1], "ppm");
            }
            s13C.update();

            if (c13C.solvent_label_xy) {
                placeSolventLabel(doc, p13C, s13C, c13C, solvHtml, true);
            }
            p13C.title = c13C.title || ("13C NMR (" + cfg.c13_mhz + " MHz, " + cfg.solvent + ")");
            p13C.update();
        }

        for (var t = 0; t < twoDTypes.length; t++) {
            var tp = twoDTypes[t];
            if (spcMap[tp]) spcMap[tp].page.title = spcMap[tp].cfg.title || tp;
        }

        doc.update();
        serialization.save(outRawMnova, "mnova");
        log("Saved formatted raw mnova: " + outRawMnova);
        doc.close();
    } catch (e) {
        log("FATAL ERR: " + e);
    }

    if (cfg && cfg.paths && cfg.paths.scratch_dir) {
        var f = new File(cfg.paths.scratch_dir.replace(/\\/g, "/") + "/format_nmr_log.txt");
        f.open(File.WriteOnly);
        var ts = new TextStream(f);
        ts.write(lines.join("\n"));
        ts.flush();
        f.close();
    }
    if (!Application.mainWindow.hasGui) Application.quit();
}

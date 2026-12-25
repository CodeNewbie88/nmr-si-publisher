// Headless MestReNova Stage-2 Auditor (with 2D External Trace Dynamic-Range Quantitative Diagnostics).
// Caller prepends:
//   var AUDIT_IN_MNOVA = "...";
//   var AUDIT_OUT_JSON = "...";
function auditMnovaDocument() {
    var result = { ok: false, pages: [], dynamic_range_summary: [], errors: [] };
    try {
        var opened = serialization.open(AUDIT_IN_MNOVA);
        if (!opened) throw "Failed to open " + AUDIT_IN_MNOVA;
        var doc = Application.mainWindow.activeDocument;
        if (!doc || !doc.isValid()) throw "Active document invalid";

        for (var p = 0; p < doc.pageCount(); p++) {
            var pg = doc.page(p);
            var pgInfo = { pageIndex: p, title: pg.title, itemCount: pg.itemCount(), spectra: [] };
            for (var k = 0; k < pg.itemCount(); k++) {
                var itm = pg.item(k);
                var spc = new NMRSpectrum(itm);
                if (!spc || !spc.isValid()) continue;
                var info = {
                    itemIndex: k,
                    dim: spc.dimCount,
                    expType: spc.experimentType,
                    solvent: spc.solvent,
                    freq1: spc.frequency(1),
                    freq2: spc.dimCount >= 2 ? spc.frequency(2) : null,
                    nuc1: spc.nucleus(1, false),
                    nuc2: spc.dimCount >= 2 ? spc.nucleus(2, false) : null,
                    realMax: spc.dimCount === 1 ? spc.realMax : null,
                    scaleLimits: spc.getScaleLimits(),
                    fullScaleLimits: spc.getFullScaleLimits(),
                    threshold: spc.dimCount >= 2 ? spc.threshold : null,
                    peaks: [],
                    integrals: [],
                    dynamic_range: null
                };
                if (spc.dimCount === 1) {
                    var pks = spc.peaks();
                    var minPosPeak = 1e30;
                    var maxPosPeak = 0;
                    var minCompPeak = 1e30;
                    var maxCompPeak = 0;
                    for (var i = 0; i < pks.count; i++) {
                        var pk = pks.at(i);
                        var inten = pk.intensity;
                        info.peaks.push({
                            delta: pk.delta(1),
                            intensity: inten,
                            type: pk.type
                        });
                        if (inten > 0) {
                            if (inten < minPosPeak) minPosPeak = inten;
                            if (inten > maxPosPeak) maxPosPeak = inten;
                            if (pk.type === Peak.Compound) {
                                if (inten < minCompPeak) minCompPeak = inten;
                                if (inten > maxCompPeak) maxCompPeak = inten;
                            }
                        }
                    }
                    var refMin = (minCompPeak < 1e29) ? minCompPeak : ((minPosPeak < 1e29) ? minPosPeak : null);
                    var refMax = Math.max(spc.realMax || 0, maxPosPeak);
                    if (refMin && refMin > 0 && refMax > 0) {
                        var ratio = refMax / refMin;
                        var tier = "moderate_le_15";
                        var recommendation = "Auto Plan A linear zero-clipping (traces.*.size = 0.18-0.21)";
                        if (ratio > 20.0) {
                            tier = "high_gt_20_prompt_user";
                            recommendation = "High dynamic range (>20:1): MUST prompt user to choose Plan A (linear zero-clipping, traces=0.20-0.22) or Plan B (weak-peak priority, traces=0.17-0.18 with single-peak top clip)";
                        } else if (ratio > 15.0) {
                            tier = "borderline_15_to_20";
                            recommendation = "Borderline dynamic range (15-20:1): recommend Plan A linear zero-clipping (traces=0.20-0.21)";
                        }
                        info.dynamic_range = {
                            overall_max: refMax,
                            weakest_target_peak: refMin,
                            max_to_min_ratio: Math.round(ratio * 10.0) / 10.0,
                            tier: tier,
                            recommendation: recommendation
                        };
                        result.dynamic_range_summary.push({
                            pageIndex: p,
                            nucleus: info.nuc1,
                            max_to_min_ratio: info.dynamic_range.max_to_min_ratio,
                            tier: tier,
                            recommendation: recommendation
                        });
                    }

                    var ints = spc.integrals();
                    for (var j = 0; j < ints.count; j++) {
                        var ig = ints.at(j);
                        info.integrals.push({
                            from: ig.rangeMin(1),
                            to: ig.rangeMax(1),
                            norm: ig.integralValue() / (ints.normValue || 1.0)
                        });
                    }
                }
                pgInfo.spectra.push(info);
            }
            result.pages.push(pgInfo);
        }
        result.ok = true;
        doc.close();
    } catch (e) {
        result.errors.push(String(e));
    }

    var f = new File(AUDIT_OUT_JSON);
    f.open(File.WriteOnly);
    var ts = new TextStream(f);
    ts.write(JSON.stringify(result, null, 2));
    ts.flush();
    f.close();
    if (!Application.mainWindow.hasGui) Application.quit();
}

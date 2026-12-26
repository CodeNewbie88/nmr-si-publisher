// Generic JSON-driven MestReNova (-nogui) Stage-3A Finalizer:
// 1) Restores vibrant Red-Blue palettes on 2D pages after #000080 -> #000000 patch
// 2) Saves structure-free formatted .mnova
// 3) Embeds text-stripped clean black .cdx structure + bold Arial 10pt label onto every page
// 4) Saves structure-embedded .mnova, exports 100% vector PDF + 600 dpi page PNGs
// Caller prepends: var JOB_CONFIG_PATH = "C:/.../job.json";
function finalizeNMRFromConfig() {
    var lines = [];
    function log(s) { lines.push(String(s)); }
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
        var inPatched = scratch + "/formatted_black.mnova";
        var outCleanMnova = scratch + "/final_no_struct.mnova";
        var outStructMnova = scratch + "/final_with_struct.mnova";
        var outVecPdf = scratch + "/final_with_struct_vector.pdf";
        var cleanCdx = scratch + "/structure_clean.cdx";
        var cleanMol = scratch + "/structure_clean.mol";
        var structImportPath = (new File(cleanCdx).exists) ? cleanCdx : ((new File(cleanMol).exists) ? cleanMol : "");
        var nmr = cfg.nmr_processing || {};
        var compLabel = cfg.compound_name || "1";

        serialization.open(inPatched);
        var doc = Application.mainWindow.activeDocument;
        if (!doc || !doc.isValid()) throw "Invalid patched mnova document";

        // Restore 2D monochrome palettes (HSQC negative CH2 blue, etc.)
        for (var p = 0; p < doc.pageCount(); p++) {
            var pg = doc.page(p);
            var spc = new NMRSpectrum(pg.item(0));
            if (spc && spc.isValid() && spc.dimCount >= 2) {
                spc.setProperty("palette", "Green-Blue (Monochrome)");
                spc.setProperty("palette", "Red-Blue (Monochrome)");
                spc.update();
                pg.update();
            }
        }
        doc.update();
        serialization.save(outCleanMnova, "mnova");
        log("Saved clean structure-free mnova: " + outCleanMnova);

        // Embed clean unnumbered black structure into every page
        var placements = nmr.structure_placements || [];
        var bondSz = (nmr.style && nmr.style.embed_bond_size) ? nmr.style.embed_bond_size : 7.6;

        for (var p = 0; p < doc.pageCount(); p++) {
            doc.setCurPageIndex(p);
            var pg = doc.page(p);
            var spc0 = new NMRSpectrum(pg.item(0));
            var is2D = (spc0 && spc0.isValid() && spc0.dimCount >= 2);
            var defDx = 38, defDy = 46;
            if (is2D) {
                // Automatically shift top-left 2D structure right & down when trace strip is widened beyond 0.13!
                var trH = Number(spc0.getProperty("traces.horizontal.size")) || 0.20;
                var trV = Number(spc0.getProperty("traces.vertical.size")) || 0.20;
                var extraX = Math.max(0, trV - 0.13) * pg.item(0).width;
                var extraY = Math.max(0, trH - 0.13) * pg.item(0).height;
                defDx = 50 + extraX;
                defDy = 46 + extraY;
            }
            var pl = placements[p] || { dx: defDx, dy: defDy };
            if (!structImportPath) {
                log("WARN: Neither structure_clean.cdx nor structure_clean.mol found in scratch; skipping structure embed on page " + (p + 1));
                continue;
            }
            serialization.importFile(structImportPath, "", doc);
            var molItem = pg.item(pg.itemCount() - 1);
            var mol = new Molecule(molItem);
            if (mol && mol.isValid()) {
                var gp = mol.graphicProperties();
                gp.showTermC = false;
                gp.showAllC = false;
                gp.showOthers = true;
                gp.showLabel = false;
                gp.atomFontColor = "#000000";
                gp.numberFontColor = "#000000";
                gp.averageBondSize = bondSz;
                gp.bondSpacing = 0.14;
                gp.boldWidth = 1.0;
                mol.setGraphicProperties(gp);
                molItem.update();

                molItem.translate((pg.left + pl.dx) - molItem.left, (pg.top + pl.dy) - molItem.top);
                molItem.update();

                var lbl = new Text(draw.text("<span style=\"font-family:'Arial'; font-size:10pt; font-weight:bold; color:#000000;\">" + compLabel + "</span>", true));
                var lx = molItem.left + (molItem.width - lbl.width) / 2.0;
                var ly = molItem.top + molItem.height - 1.5;
                lbl.translate(lx - lbl.left, ly - lbl.top);
                lbl.update();
            }
            pg.update();
        }

        doc.update();
        serialization.save(outStructMnova, "mnova");
        serialization.save(outVecPdf, "pdf");
        log("Saved struct mnova + vector PDF");

        for (var p = 0; p < doc.pageCount(); p++) {
            var pm = doc.page(p).toPixmap(600);
            var ok = pm.save(scratch + "/hi600_p" + (p + 1) + ".png", "PNG");
            log("Exported 600dpi page " + (p + 1) + ": " + ok + " (" + pm.width + "x" + pm.height + ")");
        }
        doc.close();
    } catch (e) {
        log("FATAL ERR: " + e);
    }

    if (cfg && cfg.paths && cfg.paths.scratch_dir) {
        var f = new File(cfg.paths.scratch_dir.replace(/\\/g, "/") + "/finalize_nmr_log.txt");
        f.open(File.WriteOnly);
        var ts = new TextStream(f);
        ts.write(lines.join("\n"));
        ts.flush();
        f.close();
    }
    if (!Application.mainWindow.hasGui) Application.quit();
}

import QtQuick 2.15
import MuseScore 3.0
import FileIO 3.0

MuseScore {
    title: "Reflets Metatag Spike"
    description: "Tries ways to stamp a metaTag so the score counts as changed; mode.txt picks the way."
    version: "0.0.4"
    requiresScore: true

    FileIO { id: out }
    FileIO { id: modeFile }

    onRun: {
        var folder = Qt.resolvedUrl(".").toString().replace("file:///", "")
        out.source = folder + "log.txt"
        modeFile.source = folder + "mode.txt"
        var mode = modeFile.read().trim()
        var line = "mode=" + mode + " before=" + curScore.metaTag("refletsSpike")
        var stamp = String(Date.now())
        if (mode === "props") {
            for (var k in curScore)
                if (typeof curScore[k] !== "function")
                    line += " " + k + "=" + curScore[k]
        } else {
            curScore.startCmd("Reflets: spike " + mode)
            curScore.setMetaTag("refletsSpike", stamp)
            if (mode === "color") {
                var c = curScore.newCursor()
                c.rewind(0)
                var el = c.element
                var color = el.color
                el.color = "#010203"
                el.color = color
            }
            curScore.endCmd(false)
            line += " set=" + stamp
        }
        out.write((out.exists() ? out.read() : "") + line + "\n")
    }
}

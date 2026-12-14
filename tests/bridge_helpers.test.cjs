// Exercise the JavaScript helpers without starting MuseScore. FileIO and Qt are stand-ins.
const assert = require("node:assert/strict")
const fs = require("node:fs")
const path = require("node:path")
const vm = require("node:vm")
const test = require("node:test")

const source = fs.readFileSync(path.join(__dirname, "../plugin/reflets-bridge.qml"), "utf8")
const functions = source.match(/^    function \w+\([\s\S]*?^    }/gm)

function helpers(folder, secret) {
    const context = {
        Qt: { resolvedUrl: name => new URL(name, folder), md5: () => "session-token" },
        secretFile: { exists: () => secret !== undefined, read: () => secret },
    }
    vm.runInNewContext(functions.join("\n"), context)
    return context
}

test("session tokens require a valid installer secret", () => {
    const folder = "file:///home/me/plugins/"
    for (const secret of [undefined, "", "bad", "g".repeat(64)]) {
        assert.equal(helpers(folder, secret).sessionToken(), "")
    }
    assert.equal(helpers(folder, "a".repeat(64)).sessionToken(), "session-token")
})

test("exports stay inside the plugin folder and use MusicXML", () => {
    const { exportAllowed } = helpers("file:///home/me/Reflets%20Test/")
    assert.ok(exportAllowed("/home/me/Reflets Test/checkpoints/test.musicxml"))
    for (const file of ["Reflets Test2/a.musicxml", "reflets test/a.musicxml",
                        "Reflets Test/../a.musicxml", "Reflets Test/a.txt"]) {
        assert.equal(exportAllowed("/home/me/" + file), false)
    }
    const windows = helpers("file:///C:/Users/Me/Reflets%20Test/")
    assert.ok(windows.exportAllowed("c:\\Users\\Me\\Reflets Test\\test.musicxml"))
    assert.equal(windows.exportAllowed("C:\\Users\\Me\\Reflets Test\\..\\test.musicxml"), false)
})

test("a renamed copy gets an independent identifier on first write", () => {
    const ctx = helpers("file:///home/me/plugins/")
    const tags = new Map()
    ctx.curScore = {
        scoreName: "Study",
        metaTag: key => tags.get(key) || "",
        setMetaTag: (key, value) => tags.set(key, value),
    }
    ctx.identify()
    const id = tags.get("refletsId")
    assert.match(id, /^[a-f0-9]{24}$/)
    ctx.identify()
    assert.equal(tags.get("refletsId"), id)
    ctx.curScore.scoreName = "Study copy"
    ctx.identify()
    assert.notEqual(tags.get("refletsId"), id)
    assert.equal(tags.get("refletsName"), "Study copy")
})

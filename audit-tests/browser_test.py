# Regression suite is served only on loopback; no deployment.
import json
import pathlib
import subprocess
import sys
import time
import urllib.request
from playwright.sync_api import sync_playwright, expect

ROOT = pathlib.Path(__file__).resolve().parents[1]
SERVER = subprocess.Popen([sys.executable, "-m", "http.server", "8765", "--bind", "127.0.0.1"], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
URL = "http://127.0.0.1:8765/"
KEY = "classicalApologeticsProgressV3"

def state(p):
    return p.evaluate("(key) => JSON.parse(localStorage.getItem(key) || '{}')", KEY)

def close(p):
    p.locator("#closeModal").click()
    expect(p.locator("#modal")).to_be_hidden()

def full_score(p, form, answers):
    for i, a in enumerate(answers):
        p.locator(form + " fieldset").nth(i).locator(f'input[value="{a}"]').check()
    p.locator(form + ' button[type="submit"]').click()

def guard(p, form, key, count):
    before = state(p).get(key)
    p.locator(form + ' button[type="submit"]').click()
    expect(p.locator(form + ' [data-incomplete-message]')).to_contain_text(str(count))
    assert state(p).get(key) == before, (key, "blank changed score")
    p.locator(form + " fieldset").first.locator("input").first.check()
    p.locator(form + ' button[type="submit"]').click()
    expect(p.locator(form + ' [data-incomplete-message]')).to_contain_text(str(count - 1))
    assert state(p).get(key) == before, (key, "partial changed score")

def inspect_layout(p):
    assert p.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 2"), "page overflow"
    assert p.locator("#questionGrid article[id^=question-]").count() == 23

try:
    for i in range(50):
        try:
            urllib.request.urlopen(URL, timeout=1).close()
            break
        except OSError:
            time.sleep(.1)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={"width": 1440, "height": 900}, accept_downloads=True)
        page = ctx.new_page()
        errors = []
        failed = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("response", lambda r: failed.append((r.status,r.url)) if r.status >= 400 and r.url.startswith(URL) else None)
        page.on("dialog", lambda d: d.accept())
        page.goto(URL)
        expect(page.locator("#question-23")).to_be_visible()
        inspect_layout(page)
        print("PASS: desktop initial render and all 23 study cards", flush=True)

        for key, opener, form, answer_expr in [
            ("pre", "#startPreTest", "#testForm", "tests.pre.map(x=>x.a)"),
            ("post", "#startPostTest", "#testForm", "tests.post.map(x=>x.a)"),
            ("step1Checkpoint", '#progress [data-open-quick="step1"]', "#step1CheckpointForm", "step1QuickReference.questions.map(x=>x.a)"),
            ("step2Checkpoint", '#progress [data-open-quick="step2"]', "#step2CheckpointForm", "step2QuickReference.questions.map(x=>x.a)"),
        ]:
            answers = page.evaluate(answer_expr)
            page.locator(opener).click()
            guard(page, form, key, len(answers))
            full_score(page, form, answers)
            assert state(page)[key]["score"] == len(answers), key
            close(page)
            page.reload()
            assert state(page)[key]["score"] == len(answers), (key, "reload")
            page.locator(opener).click()
            guard(page, form, key, len(answers))
            close(page)
            assert state(page)[key]["score"] == len(answers), (key,"abandon")
            print("PASS:", key, "blank/partial/abandoned attempts, scoring and reload", flush=True)

        page.locator("#startPreTest").click()
        answers = page.evaluate("tests.pre.map(x=>(x.a+1)%4)")
        full_score(page,"#testForm", answers)
        close(page)
        assert state(page)["pre"]["score"] == 20
        assert state(page)["preRetake"]["score"] == 0
        expect(page.locator("#preRetakeScore")).to_contain_text("0/20")
        page.locator("#startPostTest").click()
        full_score(page, "#testForm", page.evaluate("tests.post.map(x=>(x.a+1)%4)"))
        close(page)
        assert state(page)["post"]["score"] == 0
        print("PASS: baseline protection and legitimate zero scores", flush=True)

        page.locator("#question-9").click()
        page.locator('#modal [data-open-quick="step1"]').click()
        expect(page.locator("#step1Recall")).to_be_visible()
        page.locator("#step1Recall").fill("Kalam begins; contingency depends.")
        page.locator("#step1Skip").click()
        expect(page.locator("#modalTitle")).to_contain_text("miracles", ignore_case=True)
        close(page)

        page.locator("#question-20").click()
        page.locator("#practiceInput").fill("A response for Study 20.")
        page.locator("#revealModel").click()
        page.locator("#toggleComplete").click()
        expect(page.locator("#practiceInput")).to_have_value("A response for Study 20.")
        close(page)
        page.reload()
        page.locator("#question-20").click()
        expect(page.locator("#practiceInput")).to_have_value("A response for Study 20.")
        page.locator('#modal [data-open-quick="step2"]').click()
        page.locator("#step2Recall").fill("Historical evidence first.")
        page.locator("#step2ChallengeInput").fill("My checkpoint answer.")
        page.locator("#step2ChallengeModel").click()
        page.locator("#step2PushbackInput").fill("My follow-up.")
        page.locator("#step2SkipPost").click()
        expect(page.locator("#testForm")).to_be_visible()
        close(page)
        page.reload()
        page.locator('#progress [data-open-quick="step2"]').click()
        expect(page.locator("#step2Recall")).to_have_value("Historical evidence first.")
        expect(page.locator("#step2ChallengeInput")).to_have_value("My checkpoint answer.")
        page.locator("#step2ChallengeModel").click()
        expect(page.locator("#step2PushbackInput")).to_have_value("My follow-up.")
        close(page)
        print("PASS: sequential navigation, lesson/checkpoint writing and reload", flush=True)

        page.locator("#search").fill("resurrection")
        expect(page.locator("#question-14")).to_be_visible()
        page.locator('#progress [data-open-quick="step1"]').click()
        expect(page.locator("#step1Recall")).to_have_value("Kalam begins; contingency depends.")
        close(page)
        page.locator("#search").fill("")
        page.locator("#category").select_option("step2")
        expect(page.locator("#question-1")).to_have_count(0)
        page.locator("#category").select_option("all")
        print("PASS: search/filter and review access", flush=True)

        page.locator('[data-practice-mode="diagnose"]').click()
        for i in range(5):
            answer = page.evaluate("diagnosisRound[diagnosisPosition].entryKey")
            page.locator(f'[data-diagnose="{answer}"]').click()
            page.locator("#nextDiagnosis").click()
        expect(page.locator("#diagnoseCard")).to_contain_text("5/5")
        page.locator('[data-practice-mode="conversation"]').click()
        page.locator("#scenarioSelect").select_option("hurtandhistory")
        page.locator("#startScenario").click()
        for i in range(4):
            text = page.evaluate("currentScenario.nodes[currentNodeId].options.find(o=>o.grade==='strong').text")
            page.locator("#conversationPractice").get_by_role("button", name=text, exact=True).click()
        expect(page.locator("#conversationPractice")).to_contain_text("Strong: 4")
        page.locator('[data-practice-mode="build"]').click()
        page.locator("#buildScenarioSelect").select_option("scripture")
        page.locator("#startBuildScenario").click()
        n = page.evaluate("1+currentBuildScenario().build.followUps.length")
        for i in range(n):
            page.locator("#promptAnswer").fill(f"Conversation response {i}")
            page.locator("#advanceBuild").click()
        page.locator("#showPromptModel").click()
        expect(page.locator("#promptModel")).to_contain_text("One way to handle the whole exchange")
        page.reload()
        page.locator('[data-practice-mode="build"]').click()
        page.locator("#buildScenarioSelect").select_option("scripture")
        page.locator("#startBuildScenario").click()
        expect(page.locator("#promptAnswer")).to_have_value("Conversation response 0")
        print("PASS: all three Practice Lab modes and saved responses", flush=True)

        with page.expect_download() as dl:
            page.locator("#exportProgress").click()
        export = pathlib.Path(dl.value.path()).read_bytes()
        assert json.loads(export)["state"]["drafts"]["study:20"] == "A response for Study 20."
        page.locator("#importProgressFile").set_input_files({"name":"legacy.json","mimeType":"application/json","buffer":json.dumps({"state":{"version":7,"completed":[1],"pre":{"score":14,"total":20}}}).encode()})
        expect(page.locator("#preScore")).to_contain_text("14/20")
        page.locator("#importProgressFile").set_input_files({"name":"backup.json","mimeType":"application/json","buffer":export})
        expect(page.locator("#preScore")).to_contain_text("20/20")
        assert state(page)["drafts"]["study:20"] == "A response for Study 20."
        print("PASS: real download and legacy/new backup upload", flush=True)
        page.locator("#question-1").focus()
        page.keyboard.press("Enter")
        expect(page.locator("#modal")).to_be_visible()
        page.keyboard.press("Escape")
        expect(page.locator("#modal")).to_be_hidden()
        assert page.evaluate("document.activeElement.id") == "question-1"
        print("PASS: basic keyboard modal operation", flush=True)
        paths = page.evaluate("questions.map(q=>studyDirectPath(q.id))")
        for path in paths:
            r = page.request.get(URL.rstrip("/") + path)
            assert r.ok, path
        assert not errors, errors
        assert not failed, failed
        ctx.close()

        mobile = browser.new_context(viewport={"width":390,"height":844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        mp = mobile.new_page()
        mp.goto(URL)
        expect(mp.locator("#question-23")).to_be_visible()
        inspect_layout(mp)
        mp.locator("#question-9").click()
        mp.locator('#modal [data-open-quick="step1"]').click()
        expect(mp.locator("#step1Recall")).to_be_visible()
        assert mp.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 2")
        close(mp)
        mobile.close()
        browser.close()
        print("PASS: mobile Chromium layout and checkpoint navigation", flush=True)
finally:
    SERVER.terminate()
    SERVER.wait()

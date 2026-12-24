from threading import Thread
from werkzeug.serving import make_server
from playwright.sync_api import sync_playwright, expect
from services.auth_service import create_user
from uuid import uuid4


def test_browser(app):
    server = make_server("127.0.0.1", 0, app, threaded=True)
    Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/"
    errors = []
    pw = uuid4().hex[:8]
    create_user("Test Manager", "manager@example.com", "9000000001", pw, role="admin")
    with sync_playwright() as play:
        browser = play.chromium.launch(channel="msedge", headless=True)

        def new():
            p = browser.new_page()
            p.route(
                "https://fonts.**",
                lambda r: r.fulfill(status=200, content_type="text/css", body=""),
            )
            p.on("pageerror", lambda e: errors.append(str(e)))
            p.on(
                "response",
                lambda r: (
                    errors.append(str(r.status) + r.url) if r.status >= 400 else None
                ),
            )
            p.set_default_timeout(12000)
            p.goto(url, wait_until="domcontentloaded")
            p.wait_for_selector(".hero")
            return p

        expect.set_options(timeout=12000)
        p = new()
        p.emulate_media(reduced_motion="no-preference")
        assert p.evaluate("""async () => {
            await document.fonts.ready;
            return ["Fraunces", "DM Sans"].every(family =>
                Array.from(document.fonts).some(font => font.family.replaceAll('"', '') === family && font.status === "loaded"));
        }""")

        def check():
            assert not p.evaluate(
                "document.documentElement.scrollWidth>innerWidth"
            ), p.url

        for w, h in [
            (360, 800),
            (390, 844),
            (412, 915),
            (768, 1024),
            (1366, 768),
            (1440, 900),
            (1920, 1080),
        ]:
            p.set_viewport_size(dict(width=w, height=h))
            check()
            if w < 900:
                p.click(".menu-toggle")
                expect(p.locator("nav")).to_be_visible()
                p.click(".menu-toggle")
            if w in (360, 1366):
                p.screenshot(path=f"../preview-{w}.png")
        for lang in ["te", "hi", "en"]:
            p.select_option("#language-selector", lang)
            expect(p.locator("html")).to_have_attribute("lang", lang)
            label = {"te": "మెనూ చూడండి", "hi": "मेन्यू देखें", "en": "Explore menu"}[
                lang
            ]
            expect(p.locator(".hero a.primary")).to_contain_text(label)
            p.reload(wait_until="domcontentloaded")
            expect(p.locator(".hero a.primary")).to_contain_text(label)
            p.set_viewport_size(dict(width=360, height=800))
            check()

        def fill(page, **values):
            for k, v in values.items():
                page.fill(f'input[name="{k}"]', v)

        def login(page, email):
            page.evaluate("location.hash='login'")
            fill(page, email=email, password=pw)
            page.click("#login button")

        p.evaluate("hash => { location.hash = hash }", "#register")
        fill(
            p,
            name="Demo Customer",
            email="demo@example.com",
            phone="9000000000",
            password=pw,
            confirm_password=pw,
        )
        expect(p.locator("#register input[name=password]")).to_have_attribute(
            "minlength", "8"
        )
        p.click("#register button")
        p.wait_for_selector("#login")
        login(p, "demo@example.com")
        p.wait_for_selector("#filter")
        p.set_viewport_size(dict(width=360, height=800))
        check()
        assert p.locator(".tile").count() >= 60
        p.eval_on_selector_all(".tile img", "els=>els.forEach(el=>el.loading='eager')")
        assert p.eval_on_selector_all(
            ".tile img",
            "async els=>{await Promise.all(els.map(i=>i.decode()));return els.every(i=>i.naturalWidth>0)}",
        )
        sources = p.eval_on_selector_all(".tile img", "els => els.map(i=>i.currentSrc)")
        assert len(set(sources)) >= 60 and all("placeholder" not in s for s in sources)
        p.fill("#search input", "Biryani")
        p.click("#search button")
        expect(p.locator(".tile")).to_have_count(5)
        p.select_option("[name=diet]", "Veg")
        p.click("#filter button")
        expect(p.locator(".tile .veg")).to_have_count(3)
        expect(p.locator("[name=diet]")).to_have_value("Veg")
        expect(p.locator(".tile .meat")).to_have_count(0)
        assert all(
            "Biryani" in name for name in p.locator(".tile h3").all_text_contents()
        )
        p.locator(".tile a").first.click()
        p.wait_for_selector("main .narrow .tile")
        p.evaluate("""() => {
            window.effectsSeen = [];
            new MutationObserver(records => {
              for (const record of records) for(const node of record.addedNodes)
                if(node.classList?.contains('feedback-particle')) effectsSeen.push(node.className);
            }).observe(document.body,{childList:true});
        }""")
        p.click("[data-action=favorite]")
        p.wait_for_selector("[aria-pressed=true]")
        assert p.evaluate("effectsSeen.some(s=>s.includes('heart-spark'))")
        p.click("[data-action=add]")
        expect(p.locator("#count")).to_have_text("1")
        assert p.evaluate("effectsSeen.some(s=>s.includes('cart-flight'))")
        expect(p.locator(".feedback-particle")).to_have_count(0)
        p.emulate_media(reduced_motion="reduce")
        p.evaluate("window.effectsSeen=[]")
        p.click("[data-action=favorite]")
        expect(p.locator("[data-action=favorite]")).to_have_attribute(
            "aria-pressed", "false"
        )
        p.click("[data-action=favorite]")
        expect(p.locator("[data-action=favorite]")).to_have_attribute(
            "aria-pressed", "true"
        )
        assert p.evaluate("effectsSeen.length===0")
        p.emulate_media(reduced_motion="no-preference")
        p.evaluate("hash => { location.hash = hash }", "#account")
        p.wait_for_selector('main a[href="#profile"]')
        check()
        p.click('main a[href="#favorites"]')
        expect(p.locator(".tile")).to_have_count(1)
        p.click(".cart-link")
        p.reload(wait_until="domcontentloaded")
        expect(p.locator("#count")).to_have_text("1")
        p.click("[data-action=plus]")
        expect(p.locator("#count")).to_have_text("2")
        p.click('[href="#checkout"]')
        p.wait_for_selector("#checkout")
        check()
        fill(
            p,
            house_number="101",
            street="Park Road",
            city="Tirupati",
            state="Andhra Pradesh",
            pincode="517501",
        )
        p.click("#checkout button")
        p.wait_for_selector("ol")
        check()
        p.evaluate("hash => { location.hash = hash }", "#orders")
        p.click("main a.line")
        p.wait_for_selector("ol")
        expect(p.locator('[data-id="cancel"]')).to_be_visible()
        a = new()
        login(a, "manager@example.com")
        a.wait_for_selector("aside")
        a.click('aside a[href="#admin/orders"]')
        a.click("main a.line")
        a.click("[data-action=advance]")
        expect(a.locator("ol")).to_contain_text("Confirmed")
        p.bring_to_front()
        expect(p.locator("ol")).to_contain_text("Confirmed", timeout=25000)
        expect(p.locator('[data-id="cancel"]')).to_have_count(0)
        for stage in ("Preparing", "Out for Delivery", "Delivered"):
            a.click("[data-action=advance]")
            expect(a.locator("ol")).to_contain_text(stage)
        p.click("[data-action=refresh]")
        expect(p.locator("ol")).to_contain_text("Delivered")
        p.evaluate("hash => { location.hash = hash }", "#account")
        expect(p.locator("main a.line").first).to_contain_text("Delivered")
        a.evaluate("hash => { location.hash = hash }", "#admin/customers")
        a.get_by_role("link", name="Demo Customer").click()
        expect(a.locator("#results a.line")).to_have_count(1)
        a.select_option("#status", "Cancelled")
        expect(a.locator("#results a.line")).to_have_count(0)
        expect(a.locator("#results")).to_contain_text("No matching orders")
        a.select_option("#status", "Delivered")
        expect(a.locator("#results a.line")).to_have_count(1)
        p.evaluate("hash => { location.hash = hash }", "#profile")
        fill(p, name="Updated Customer")
        p.click("#profile button")
        expect(p.locator("h2").first).to_have_text("Updated Customer")
        p.click("[data-action=logout]")
        p.wait_for_selector(".hero")
        a.evaluate("hash => { location.hash = hash }", "#admin/foods")
        fill(
            a,
            name="Browser test dish",
            category="Test",
            price="149.50",
            description="Fresh test plate",
        )
        a.click("#editor button")
        a.get_by_text("Browser test dish", exact=True).wait_for()
        a.get_by_text("Browser test dish", exact=True).click()
        expect(a.locator("#editor input[name=name]")).to_have_value("Browser test dish")
        fill(a, price="175")
        a.click("#editor button")
        expect(a.locator(".line").filter(has_text="Browser test dish")).to_contain_text(
            "175.00"
        )
        a.locator(".line").filter(has_text="Browser test dish").locator(
            "button"
        ).click()
        expect(a.locator(".line").filter(has_text="Browser test dish")).to_contain_text(
            "Unavailable"
        )
        for width in [360, 768, 1366]:
            a.set_viewport_size(dict(width=width, height=800))
            assert not a.evaluate("document.documentElement.scrollWidth>innerWidth")
        assert not errors, errors
        browser.close()
    server.shutdown()

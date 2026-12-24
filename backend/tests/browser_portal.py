"""End-to-end admin UI tests on the conftest in-memory database."""

import os
from pathlib import Path
from threading import Thread
from uuid import uuid4

from playwright.sync_api import sync_playwright, expect
from werkzeug.serving import make_server

from test_portal import manager, place
from test_shop import sign


def test_portal_browser(app):
    customer = app.test_client()
    sign(customer)
    order = place(customer)
    account, _ = manager()
    server = make_server("127.0.0.1", 0, app, threaded=True)
    Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/admin"
    errors = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="msedge", headless=True)
            p = browser.new_page(viewport={"width": 1366, "height": 840})
            p.set_default_timeout(8000)
            p.on("pageerror", lambda e: errors.append(str(e)))
            p.goto(url)
            expect(p.locator("#sign-in")).to_be_visible()

            def widths():
                for w in (360, 390, 768, 1024, 1366):
                    p.set_viewport_size(dict(width=w, height=840))
                    p.wait_for_timeout(260)
                    assert not p.evaluate(
                        "document.documentElement.scrollWidth>innerWidth"
                    ), (w, p.url)

            widths()

            def login():
                p.fill("[name=email]", account["email"])
                p.fill("[name=password]", account["password"])
                p.check("#show")
                expect(p.locator("[name=password]")).to_have_attribute("type", "text")
                p.uncheck("#show")
                p.click("#sign-in button")
                p.wait_for_selector(".metrics")

            login()
            widths()
            p.click("[data-do=theme]")
            p.click("aside [data-do=collapse]")
            p.click("aside [data-do=collapse]")

            def section(name):
                p.click(f'nav a[href="#{name}"]')

            p.click('[data-do=filter][data-key=Pending]')
            expect(p.locator("[name=status]")).to_have_value("Pending")
            p.click("[data-do=reset]")
            expect(p.locator("[name=status]")).to_have_value("")
            p.fill("[name=q]", order["order_id"])
            p.wait_for_selector('#results [data-key="' + order["order_id"] + '"]')
            expect(p.locator("#results tbody tr")).to_have_count(1)
            p.click("#results [data-do=order]")
            for state in ("Confirmed", "Preparing", "Out for Delivery", "Delivered"):
                p.click("#sheet [data-do=advance]")
                if state == "Delivered":
                    p.click("#confirm [value=yes]")
                expect(p.locator("#results .badge").first).to_have_text(state)
                if state != "Delivered":
                    p.click("#results [data-do=order]")
            p.click("#results [data-do=order]")
            folder = os.getenv("FOODEXPRESS_SCREENSHOTS")
            if folder:
                p.screenshot(path=str(Path(folder) / "order-details.png"))
            p.click("[data-do=pay]")
            p.click("#confirm [value=yes]")
            expect(p.locator("#results .badge").last).to_have_text("Payment Completed")
            if folder:
                p.screenshot(path=str(Path(folder) / "order-management.png"))
            second = place(customer)
            p.fill("[name=q]", second["order_id"])
            p.click('#results [data-key="' + second["order_id"] + '"]')
            p.click("[data-do=cancel]")
            p.click("#confirm [value=yes]")
            expect(p.locator("#results .badge").first).to_have_text("Cancelled")
            section("analytics")
            p.click("[data-chart=monthly]")
            expect(p.locator(".chart-read")).to_be_visible()
            p.click("[data-chart=sales]")
            p.fill("[name=to]", "2000-01-01")
            p.click("#range .primary")
            expect(p.locator("#bars")).to_contain_text("after a payment confirmation")
            widths()
            section("customers")
            p.fill("[name=q]", customer.get("/api/auth/session").json["data"]["email"])
            expect(p.locator("#results tbody tr")).to_have_count(1)
            p.click("[data-do=history]")
            expect(p.locator("#results tbody tr")).to_have_count(2)
            section("foods")
            p.wait_for_selector("#results tbody")
            widths()
            p.click("[data-do=next]")
            expect(p.locator(".pager")).to_contain_text("Page 2")
            p.click("[data-do=add]")
            for k, v in dict(
                name="Staff special",
                category="Plates",
                description="Daily dish",
                price="79.50",
            ).items():
                p.fill("#dish [name=" + k + "]", v)
            p.select_option("[name=image_url]", index=1)
            p.click("#dish .primary")
            expect(p.locator("#results")).to_contain_text("Staff special")
            p.click("[data-do=feature]")
            expect(p.locator("[data-do=feature]")).to_have_text("Featured")
            p.click("[data-do=stock]")
            expect(p.locator("[data-do=stock]")).to_have_text("Sold out")
            p.click("[data-do=edit]")
            p.fill("[name=price]", "99")
            p.click("#dish .primary")
            expect(p.locator("#results")).to_contain_text("99")
            p.click("[data-do=archive]")
            p.click("#confirm [value=yes]")
            expect(p.locator("#results")).to_contain_text("Restore")
            p.click("[data-do=archive]")
            expect(p.locator("[data-do=stock]")).to_have_text("Available")
            section("profile")
            p.fill("[name=current_password]", account["password"])
            account["password"] = uuid4().hex
            p.fill("[name=password]", account["password"])
            p.fill("[name=confirm_password]", account["password"])
            p.click("#security button")
            login()
            p.set_viewport_size(dict(width=360, height=800))
            p.click("#mobile")
            p.click("aside [data-do=logout]")
            expect(p.locator("#sign-in")).to_be_visible()
            assert not errors, errors
            browser.close()
    finally:
        server.shutdown()

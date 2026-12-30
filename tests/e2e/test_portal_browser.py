from __future__ import annotations

import json
import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


BASE_URL = os.environ.get("HUDOORAK_E2E_BASE_URL", "http://127.0.0.1:8001")
SEED_PATH = Path(
    os.environ.get(
        "HUDOORAK_E2E_SEED_OUTPUT",
        "/tmp/hudoorak-portal-browser-seed.json",
    )
)
ARTIFACTS = Path(os.environ.get("HUDOORAK_E2E_ARTIFACTS", "portal-e2e-artifacts"))
ARTIFACTS.mkdir(parents=True, exist_ok=True)


def read_seed() -> dict:
    if not SEED_PATH.exists():
        raise RuntimeError(f"Seed metadata not found: {SEED_PATH}")
    return json.loads(SEED_PATH.read_text(encoding="utf-8"))


def login_and_activate_context(page, *, email: str, password: str) -> None:
    page.goto(f"{BASE_URL}/identity/", wait_until="domcontentloaded")
    expect(page.locator("#loginForm")).to_be_visible()
    page.locator("#identifier").fill(email)
    page.locator("#password").fill(password)
    page.locator("#loginButton").click()

    expect(page.locator("#signedIn")).to_be_visible(timeout=15000)
    expect(page.locator("#contextOrganization")).to_be_visible()
    expect(page.locator("#contextBranch")).to_be_visible()

    page.locator("#contextOrganization").select_option(label="مؤسسة اختبار حضورك")
    page.locator("#contextBranch").select_option(label="فرع اختبار البوابة")
    page.locator("#activateContext").click()
    expect(page.locator("#contextMessage")).to_contain_text(
        "تم تحميل سياق", timeout=15000
    )


def ensure_no_page_errors(errors: list[str], label: str) -> None:
    if errors:
        raise AssertionError(f"{label} browser page errors: " + " | ".join(errors))


def main() -> None:
    seed = read_seed()
    browser_errors: list[str] = []

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)

        # Student login, context activation, and portal data rendering.
        student_context = browser.new_context(
            viewport={"width": 1440, "height": 1000},
            locale="ar",
        )
        student_page = student_context.new_page()
        student_page.on("pageerror", lambda error: browser_errors.append(f"student: {error}"))
        login_and_activate_context(
            student_page,
            email=seed["student_email"],
            password=seed["student_password"],
        )

        session_cookie = next(
            (
                cookie
                for cookie in student_context.cookies(BASE_URL)
                if cookie["name"] == "hudoorak_session"
            ),
            None,
        )
        assert session_cookie is not None, "The browser session cookie was not issued."
        assert session_cookie.get("httpOnly") is True, "The session cookie must be HttpOnly."

        # Simulate a temporary context API outage. It must not be misreported
        # as a logged-out session, and the user must be able to retry.
        def fail_context_request(route) -> None:
            route.fulfill(
                status=503,
                content_type="application/json",
                body=json.dumps({"detail": "simulated temporary context outage"}),
            )

        student_page.route("**/api/v1/auth/contexts", fail_context_request)
        student_page.goto(f"{BASE_URL}/student/", wait_until="domcontentloaded")
        expect(student_page.locator("#portal")).to_be_visible(timeout=15000)
        expect(student_page.locator("#signinPanel")).to_be_hidden()
        expect(student_page.locator("#globalMessage")).to_contain_text(
            "تعذر تحميل المؤسسات والفروع", timeout=15000
        )
        expect(student_page.locator("#globalMessage")).not_to_contain_text(
            "simulated temporary context outage"
        )
        expect(student_page.locator("#loginLink")).to_be_hidden()
        expect(student_page.locator("#logout")).to_be_visible()
        student_page.screenshot(
            path=str(ARTIFACTS / "student-context-retry-state.png"),
            full_page=True,
        )
        student_page.unroute("**/api/v1/auth/contexts", fail_context_request)
        student_page.locator("#refresh").click()
        expect(student_page.locator("#studentContent")).to_be_visible(timeout=20000)

        expect(student_page.locator("#studentName")).to_have_text(seed["student_name"])
        expect(student_page.locator("#studentCode")).to_have_text(seed["student_code"])
        expect(student_page.locator("#enrollmentList")).to_contain_text(
            seed["specialization_name"]
        )
        expect(student_page.locator("#enrollmentList")).to_contain_text(
            seed["study_level_name"]
        )
        expect(student_page.locator("#attendanceRows")).to_contain_text(
            seed["lecture_title"]
        )
        expect(student_page.locator("#attendanceRows")).to_contain_text(
            "بانتظار إغلاق الجلسة"
        )
        student_page.screenshot(
            path=str(ARTIFACTS / "student-portal.png"),
            full_page=True,
        )

        # A normal reload must restore the existing cookie session and context.
        student_page.reload(wait_until="domcontentloaded")
        expect(student_page.locator("#studentContent")).to_be_visible(timeout=20000)
        expect(student_page.locator("#loginLink")).to_be_hidden()
        expect(student_page.locator("#logout")).to_be_visible()
        expect(student_page.locator("#studentName")).to_have_text(seed["student_name"])
        student_page.screenshot(
            path=str(ARTIFACTS / "student-portal-restored-session.png"),
            full_page=True,
        )
        ensure_no_page_errors(browser_errors, "Student")

        # Faculty session: exercise the distinct CSRF/network restoration state.
        faculty_context = browser.new_context(
            viewport={"width": 1600, "height": 1100},
            locale="ar",
        )
        faculty_page = faculty_context.new_page()
        faculty_page.on("pageerror", lambda error: browser_errors.append(f"faculty: {error}"))
        login_and_activate_context(
            faculty_page,
            email=seed["faculty_email"],
            password=seed["faculty_password"],
        )

        def fail_csrf_request(route) -> None:
            route.fulfill(
                status=503,
                content_type="application/json",
                body=json.dumps({"detail": "simulated temporary CSRF endpoint outage"}),
            )

        faculty_page.route("**/api/v1/auth/csrf", fail_csrf_request)
        faculty_page.goto(f"{BASE_URL}/faculty/", wait_until="domcontentloaded")
        expect(faculty_page.locator("#restoreErrorPanel")).to_be_visible(timeout=15000)
        expect(faculty_page.locator("#signinPanel")).to_be_hidden()
        expect(faculty_page.locator("#restoreErrorMessage")).not_to_contain_text(
            "simulated temporary CSRF endpoint outage"
        )
        expect(faculty_page.locator("#loginLink")).to_be_visible()
        expect(faculty_page.locator("#logout")).to_be_hidden()
        faculty_page.screenshot(
            path=str(ARTIFACTS / "faculty-session-retry-state.png"),
            full_page=True,
        )
        faculty_page.unroute("**/api/v1/auth/csrf", fail_csrf_request)
        faculty_page.locator("#retryRestore").click()
        expect(faculty_page.locator("#facultyContent")).to_be_visible(timeout=20000)
        expect(faculty_page.locator("#loginLink")).to_be_hidden()
        expect(faculty_page.locator("#logout")).to_be_visible()
        expect(faculty_page.locator("#sessionList")).to_contain_text(
            seed["lecture_title"]
        )
        expect(faculty_page.locator("#sessionList")).not_to_contain_text(
            seed["private_lecture_title"]
        )
        expect(faculty_page.locator("#attendanceRows")).to_contain_text(
            seed["student_name"]
        )
        expect(faculty_page.locator("#attendanceRows")).to_contain_text(
            "بانتظار إغلاق الجلسة"
        )

        # The assigned lecturer opens the session and records an enrolled student.
        expect(faculty_page.locator("#openSession")).to_be_visible(timeout=10000)
        faculty_page.locator("#openSession").click()
        expect(faculty_page.locator("#globalMessage")).to_contain_text(
            "تم فتح جلسة المحاضرة", timeout=15000
        )
        expect(faculty_page.locator("#closeSession")).to_be_visible(timeout=10000)
        mark_button = faculty_page.locator(
            '#attendanceRows [data-attendance-action="auto"]'
        )
        expect(mark_button).to_be_visible(timeout=10000)
        mark_button.click()
        expect(faculty_page.locator("#globalMessage")).to_contain_text(
            "تم تسجيل حضور الطالب", timeout=15000
        )
        expect(faculty_page.locator("#attendanceRows")).to_contain_text(
            "حاضر", timeout=15000
        )

        # The student's separate browser session reads the committed attendance fact.
        student_page.locator("#refresh").click()
        expect(student_page.locator("#attendanceRows")).to_contain_text(
            "حاضر", timeout=15000
        )
        student_page.screenshot(
            path=str(ARTIFACTS / "student-portal-after-manual-attendance.png"),
            full_page=True,
        )

        faculty_page.locator("#closeSession").click()
        expect(faculty_page.locator("#globalMessage")).to_contain_text(
            "تم إغلاق الجلسة", timeout=15000
        )
        expect(faculty_page.locator("#sessionStatus")).to_contain_text(
            "مكتملة", timeout=15000
        )
        faculty_page.screenshot(
            path=str(ARTIFACTS / "faculty-portal-session-closed.png"),
            full_page=True,
        )

        # The student's already-open portal must display the closed state
        # after explicitly refreshing the data from the shared test database.
        student_page.locator("#refresh").click()
        expect(student_page.locator("#attendanceRows")).to_contain_text(
            "مكتملة", timeout=15000
        )
        expect(student_page.locator("#attendanceRows")).to_contain_text(
            "حاضر", timeout=15000
        )

        # Student submits a correction; the underlying attendance remains unchanged pending review.
        student_page.locator("#correctionLecture").select_option(
            str(seed["lecture_session_id"])
        )
        student_page.locator("#correctionStatus").select_option("late")
        student_page.locator("#correctionReason").fill(
            "تم تسجيل وقت الحضور بصورة غير دقيقة."
        )
        student_page.locator("#submitCorrection").click()
        expect(student_page.locator("#correctionMessage")).to_contain_text(
            "تم تقديم طلب التصحيح", timeout=15000
        )
        expect(student_page.locator("#correctionRequestsRows")).to_contain_text(
            "قيد المراجعة", timeout=15000
        )
        expect(student_page.locator("#attendanceRows")).to_contain_text(
            "حاضر", timeout=15000
        )

        reviewer_context = browser.new_context(
            viewport={"width": 1600, "height": 1100},
            locale="ar",
        )
        reviewer_page = reviewer_context.new_page()
        reviewer_page.on("pageerror", lambda error: browser_errors.append(f"reviewer: {error}"))
        login_and_activate_context(
            reviewer_page,
            email=seed["reviewer_email"],
            password=seed["reviewer_password"],
        )
        reviewer_page.goto(
            f"{BASE_URL}/admin/attendance-corrections/",
            wait_until="domcontentloaded",
        )
        expect(reviewer_page.locator("#correctionRows")).to_contain_text(
            seed["lecture_title"], timeout=15000
        )
        expect(reviewer_page.locator("#correctionRows")).to_contain_text(
            seed["student_name"]
        )
        reviewer_page.locator(
            '#correctionRows button[data-action="approve"]'
        ).first.click()
        expect(reviewer_page.locator("#globalMessage")).to_contain_text(
            "تم اعتماد طلب التصحيح", timeout=15000
        )
        reviewer_page.locator("#statusFilter").select_option("approved")
        expect(reviewer_page.locator("#correctionRows")).to_contain_text(
            "معتمد", timeout=15000
        )
        reviewer_audit = reviewer_page.locator("#correctionRows details").first()
        reviewer_audit.locator("summary").click()
        expect(reviewer_audit).to_contain_text("تقديم الطلب")
        expect(reviewer_audit).to_contain_text("اعتماد التصحيح")
        expect(reviewer_audit).to_contain_text("الطالب")
        expect(reviewer_audit).to_contain_text("المسؤول")
        expect(reviewer_audit).to_contain_text("present ← late")
        reviewer_page.screenshot(
            path=str(ARTIFACTS / "attendance-correction-review-approved.png"),
            full_page=True,
        )

        student_page.locator("#refresh").click()
        expect(student_page.locator("#attendanceRows")).to_contain_text(
            "متأخر", timeout=15000
        )
        expect(student_page.locator("#correctionRequestsRows")).to_contain_text(
            "معتمد", timeout=15000
        )
        student_audit = student_page.locator("#correctionRequestsRows details").first()
        student_audit.locator("summary").click()
        expect(student_audit).to_contain_text("تقديم الطلب")
        expect(student_audit).to_contain_text("اعتماد الطلب")
        expect(student_audit).to_contain_text("تم تسجيل وقت الحضور بصورة غير دقيقة.")
        student_page.screenshot(
            path=str(ARTIFACTS / "student-portal-after-correction-approval.png"),
            full_page=True,
        )
        ensure_no_page_errors(browser_errors, "Student, Faculty and Correction Reviewer")
        reviewer_context.close()

        faculty_context.close()
        student_context.close()
        browser.close()

    report = {
        "result": "passed",
        "browser": "Chromium",
        "checks": [
            "student login and context activation",
            "HttpOnly session cookie",
            "student context API outage is not misreported as logout",
            "student context retry and academic/attendance data rendering",
            "student session restoration after browser reload",
            "login link is hidden and logout is shown only after authentication",
            "technical service errors are presented as safe Arabic messages",
            "student portal reflects faculty session closure after refresh",
            "faculty login and context activation",
            "CSRF endpoint outage is shown as a retryable service error",
            "faculty session retry and assigned lecture/roster rendering",
            "other instructor lecture is not displayed",
            "faculty can open and close only the assigned test session",
            "faculty can mark an enrolled student manually in its own open session",
            "manually recorded attendance appears in the student portal after refresh",
            "student can request correction after the lecture is completed",
            "attendance remains unchanged while the request is pending",
            "authorized branch administrator approves the request",
            "approved correction updates the student's attendance after refresh",
            "correction request and review decision appear in the audit timeline",
            "no uncaught browser page errors",
        ],
        "screenshots": sorted(path.name for path in ARTIFACTS.glob("*.png")),
    }
    (ARTIFACTS / "browser-e2e-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

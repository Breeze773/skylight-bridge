import os
import unittest
from pathlib import Path


@unittest.skipUnless(
    os.environ.get("ANDROID_E2E_TESTS") == "1",
    "Android E2E tests are disabled"
)
class TestAppiumSmoke(unittest.TestCase):

    def setUp(self):

        from appium import webdriver
        from appium.options.android import UiAutomator2Options

        udid = os.environ["ANDROID_E2E_UDID"]

        if not udid.startswith("emulator-"):
            raise RuntimeError(
                "Only Android emulators are supported"
            )

        capabilities = {
            "platformName": "Android",
            "appium:automationName": "UiAutomator2",
            "appium:deviceName": "Skylight_POC",
            "appium:udid": udid,
            "appium:appPackage": "com.android.settings",
            "appium:appActivity": ".Settings",
            "appium:noReset": True,
            "appium:forceAppLaunch": True,
            "appium:language": "en",
            "appium:locale": "US"
        }

        options = UiAutomator2Options().load_capabilities(
            capabilities
        )

        self.driver = webdriver.Remote(
            "http://127.0.0.1:4723",
            options=options
        )

        self.addCleanup(self.driver.quit)

    def test_navigate_to_apps(self):

        from appium.webdriver.common.appiumby import AppiumBy
        from selenium.webdriver.support.ui import WebDriverWait
        from selenium.webdriver.support import expected_conditions as EC

        wait = WebDriverWait(self.driver, 20)

        apps = wait.until(
            EC.element_to_be_clickable(
                (AppiumBy.XPATH, '//*[@text="Apps"]')
            )
        )

        apps.click()

        # Verify navigation to the Apps settings screen.
        see_all_apps = wait.until(
            EC.visibility_of_element_located(
                (
                    AppiumBy.XPATH,
                    '//*[contains(@text, "See all")]'
                )
            )
        )

        self.assertTrue(see_all_apps.is_displayed())

        self.assertEqual(
            self.driver.current_package,
            "com.android.settings"
        )

        # Capture evidence of successful UI navigation.
        artifacts = Path("artifacts")
        artifacts.mkdir(exist_ok=True)

        self.assertTrue(
            self.driver.save_screenshot(
                str(artifacts / "appium-smoke-test.png")
            )
        )


if __name__ == "__main__":
    unittest.main()
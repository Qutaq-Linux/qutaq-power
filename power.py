#!/usr/bin/env python3
import sys
import shutil
import subprocess
import re

from pathlib import Path

from PyQt6.QtCore import Qt, QTimer, QTranslator, QLocale
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QButtonGroup,
    QMessageBox,
    QProgressBar,
    QGroupBox,
    QSizePolicy,
)


APP_NAME = "Qutaq Power"
APP_VERSION = "1.0.0"

BASE_DIR = Path(__file__).resolve().parent
TRANSLATIONS_DIR = BASE_DIR / "translations"


class SystemInfo:
    """System power management interface."""

    def __init__(self):
        self.powerprofilesctl = shutil.which("powerprofilesctl")
        self.upower = shutil.which("upower")

    @staticmethod
    def execute(command):
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )

            if result.returncode == 0:
                return result.stdout.strip()

        except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
            pass

        return None

    def get_profiles(self):
        if not self.powerprofilesctl:
            return []

        output = self.execute([
            self.powerprofilesctl,
            "list",
        ])

        if not output:
            return []

        profiles = []

        for line in output.splitlines():
            match = re.match(
                r"^\s*\*?\s*(power-saver|balanced|performance)\s*:",
                line,
            )

            if match:
                profile = match.group(1)

                if profile not in profiles:
                    profiles.append(profile)

        return profiles

    def get_current_profile(self):
        if not self.powerprofilesctl:
            return None

        return self.execute([
            self.powerprofilesctl,
            "get",
        ])

    def set_profile(self, profile):
        if not self.powerprofilesctl:
            return False

        try:
            result = subprocess.run(
                [
                    self.powerprofilesctl,
                    "set",
                    profile,
                ],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )

            if result.returncode != 0:
                return False

            return self.get_current_profile() == profile

        except (OSError, subprocess.TimeoutExpired):
            return False

    def get_battery(self):
        if not self.upower:
            return None

        devices = self.execute([
            self.upower,
            "-e",
        ])

        if not devices:
            return None

        battery_path = None

        for device in devices.splitlines():
            device = device.strip()

            # Ignore UPower's virtual DisplayDevice.
            if re.search(r"/battery_[^/]+$", device, re.IGNORECASE):
                battery_path = device
                break

        if not battery_path:
            return None

        output = self.execute([
            self.upower,
            "-i",
            battery_path,
        ])

        if not output:
            return None

        info = {}

        for line in output.splitlines():
            if ":" not in line:
                continue

            key, value = line.split(":", 1)
            info[key.strip()] = value.strip()

        try:
            percentage = int(
                float(
                    info.get("percentage", "0").replace("%", "")
                )
            )
        except ValueError:
            percentage = 0

        return {
            "percentage": max(0, min(100, percentage)),
            "state": info.get("state", "unknown"),
            "model": info.get("model", "Unknown"),
            "time_to_empty": info.get("time to empty", ""),
            "time_to_full": info.get("time to full", ""),
        }


class ProfileButton(QPushButton):
    """Selectable power profile button."""

    def __init__(
        self,
        title,
        description,
        icon,
        profile,
    ):
        super().__init__()

        self.profile = profile

        self.setCheckable(True)
        self.setMinimumHeight(72)

        self.setCursor(
            Qt.CursorShape.PointingHandCursor
        )

        self.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(12)

        icon_label = QLabel()

        icon_label.setPixmap(
            QIcon.fromTheme(icon).pixmap(32, 32)
        )

        text_layout = QVBoxLayout()
        text_layout.setSpacing(4)

        title_label = QLabel(title)
        title_label.setStyleSheet(
            "font-weight: bold;"
        )

        description_label = QLabel(description)
        description_label.setWordWrap(True)

        description_label.setStyleSheet(
            "color: palette(placeholder-text);"
        )

        text_layout.addWidget(title_label)
        text_layout.addWidget(description_label)

        layout.addWidget(icon_label)
        layout.addLayout(text_layout, 1)


class QutaqPower(QMainWindow):

    PROFILE_INFO = {
        "power-saver": {
            "title": "Power Saver",
            "description": (
                "Reduce power consumption and extend battery life."
            ),
            "icon": "battery-low",
        },
        "balanced": {
            "title": "Balanced",
            "description": (
                "Balance performance and power consumption."
            ),
            "icon": "power-profile-balanced",
        },
        "performance": {
            "title": "Performance",
            "description": (
                "Prioritize system performance."
            ),
            "icon": "power-profile-performance",
        },
    }

    STATE_NAMES = {
        "charging": "Charging",
        "discharging": "Discharging",
        "fully-charged": "Fully charged",
        "pending-charge": "Pending charge",
        "pending-discharge": "Pending discharge",
    }

    def __init__(self):
        super().__init__()

        self.system = SystemInfo()
        self.profile_buttons = {}

        self.setWindowTitle(APP_NAME)

        self.setWindowIcon(
            QIcon.fromTheme(
                "preferences-system-power"
            )
        )

        self.resize(620, 650)
        self.setMinimumSize(500, 550)

        self.setup_ui()
        self.refresh()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(5000)

    def setup_ui(self):
        central = QWidget()
        self.setCentralWidget(central)

        main_layout = QVBoxLayout(central)

        main_layout.setContentsMargins(
            24, 22, 24, 22
        )

        main_layout.setSpacing(18)

        # Header

        header = QHBoxLayout()

        title = QLabel(
            self.tr("Power Management")
        )

        title.setStyleSheet(
            "font-size: 22px; font-weight: bold;"
        )

        header.addWidget(title)
        header.addStretch()

        main_layout.addLayout(header)

        subtitle = QLabel(
            self.tr(
                "Manage your device's power consumption and performance."
            )
        )

        subtitle.setWordWrap(True)

        main_layout.addWidget(subtitle)

        # Battery

        battery_group = QGroupBox(
            self.tr("Battery")
        )

        battery_layout = QVBoxLayout(battery_group)
        battery_layout.setSpacing(12)

        battery_header = QHBoxLayout()

        self.battery_icon = QLabel()

        self.battery_icon.setPixmap(
            QIcon.fromTheme(
                "battery-full"
            ).pixmap(36, 36)
        )

        self.battery_percentage = QLabel(
            self.tr("Checking...")
        )

        self.battery_percentage.setStyleSheet(
            "font-size: 22px; font-weight: bold;"
        )

        battery_header.addWidget(
            self.battery_icon
        )

        battery_header.addWidget(
            self.battery_percentage
        )

        battery_header.addStretch()

        battery_layout.addLayout(
            battery_header
        )

        self.battery_bar = QProgressBar()

        self.battery_bar.setRange(0, 100)
        self.battery_bar.setValue(0)
        self.battery_bar.setTextVisible(False)

        battery_layout.addWidget(
            self.battery_bar
        )

        self.battery_status = QLabel("")
        self.battery_model = QLabel("")

        battery_layout.addWidget(
            self.battery_status
        )

        battery_layout.addWidget(
            self.battery_model
        )

        main_layout.addWidget(
            battery_group
        )

        # Power profiles

        profile_group = QGroupBox(
            self.tr("Power Profile")
        )

        profile_layout = QVBoxLayout(
            profile_group
        )

        profile_layout.setSpacing(10)

        self.profile_group = QButtonGroup(self)
        self.profile_group.setExclusive(True)

        self.profiles_container = QVBoxLayout()
        self.profiles_container.setSpacing(8)

        profile_layout.addLayout(
            self.profiles_container
        )

        self.profile_status = QLabel("")
        self.profile_status.setWordWrap(True)

        profile_layout.addWidget(
            self.profile_status
        )

        main_layout.addWidget(
            profile_group
        )

        # Footer

        footer = QHBoxLayout()

        self.refresh_button = QPushButton(
            self.tr("Refresh")
        )

        self.refresh_button.setIcon(
            QIcon.fromTheme("view-refresh")
        )

        self.refresh_button.clicked.connect(
            self.refresh
        )

        footer.addWidget(
            self.refresh_button
        )

        footer.addStretch()

        main_layout.addLayout(
            footer
        )

    def create_profile_buttons(self, profiles):
        while self.profiles_container.count():
            item = self.profiles_container.takeAt(0)

            widget = item.widget()

            if widget:
                self.profile_group.removeButton(
                    widget
                )

                widget.deleteLater()

        self.profile_buttons.clear()

        for profile in profiles:
            info = self.PROFILE_INFO.get(
                profile,
                {
                    "title": profile.title(),
                    "description": "",
                    "icon": "preferences-system-power",
                },
            )

            button = ProfileButton(
                self.tr(info["title"]),
                self.tr(info["description"]),
                info["icon"],
                profile,
            )

            button.clicked.connect(
                lambda checked, p=profile:
                self.change_profile(p)
                if checked else None
            )

            self.profile_group.addButton(button)

            self.profiles_container.addWidget(
                button
            )

            self.profile_buttons[profile] = button

    def change_profile(self, profile):
        if not self.system.set_profile(profile):
            QMessageBox.warning(
                self,
                APP_NAME,
                self.tr(
                    "Unable to change the power profile."
                )
                + "\n\n"
                + self.tr(
                    "Check whether power-profiles-daemon is running and whether you have permission to change profiles."
                ),
            )

        self.refresh_profiles()

    def refresh(self):
        self.refresh_battery()
        self.refresh_profiles()

    def refresh_battery(self):
        battery = self.system.get_battery()

        if battery is None:
            self.battery_percentage.setText(
                self.tr("Not available")
            )

            self.battery_status.setText(
                self.tr(
                    "No battery detected or UPower is unavailable."
                )
            )

            self.battery_model.setText("")

            self.battery_bar.setValue(0)
            self.battery_bar.setEnabled(False)

            self.battery_icon.setPixmap(
                QIcon.fromTheme(
                    "battery-missing"
                ).pixmap(36, 36)
            )

            return

        percentage = battery["percentage"]
        state = battery["state"]

        self.battery_percentage.setText(
            f"{percentage}%"
        )

        self.battery_bar.setEnabled(True)
        self.battery_bar.setValue(percentage)

        status = self.STATE_NAMES.get(
            state,
            state.title(),
        )

        status = self.tr(status)

        if (
            state == "charging"
            and battery["time_to_full"]
        ):
            status = self.tr(
                "Charging · %1 until full"
            ).replace(
                "%1",
                battery["time_to_full"],
            )

        elif (
            state == "discharging"
            and battery["time_to_empty"]
        ):
            status = self.tr(
                "Discharging · %1 remaining"
            ).replace(
                "%1",
                battery["time_to_empty"],
            )

        self.battery_status.setText(status)

        self.battery_model.setText(
            battery["model"]
        )

        if percentage >= 75:
            icon = "battery-full"

        elif percentage >= 40:
            icon = "battery-good"

        elif percentage >= 15:
            icon = "battery-low"

        else:
            icon = "battery-caution"

        self.battery_icon.setPixmap(
            QIcon.fromTheme(icon).pixmap(36, 36)
        )

    def refresh_profiles(self):
        profiles = self.system.get_profiles()

        current = self.system.get_current_profile()

        if not profiles:
            self.profile_status.setText(
                self.tr(
                    "Power profiles are unavailable."
                )
                + "\n"
                + self.tr(
                    "Install power-profiles-daemon and make sure its service is running."
                )
            )

            for button in self.profile_buttons.values():
                button.setEnabled(False)

            return

        if set(profiles) != set(
            self.profile_buttons
        ):
            self.create_profile_buttons(profiles)

        for profile, button in self.profile_buttons.items():
            button.setEnabled(True)

            button.blockSignals(True)

            button.setChecked(
                profile == current
            )

            button.blockSignals(False)

        if current:
            info = self.PROFILE_INFO.get(
                current,
                {"title": current.title()},
            )

            self.profile_status.setText(
                self.tr("Active profile: %1").replace(
                    "%1",
                    self.tr(info["title"]),
                )
            )

        else:
            self.profile_status.setText(
                self.tr(
                    "Unable to determine the active power profile."
                )
            )


def load_translations(app):
    """Load system language translation."""

    locale = QLocale.system().name()
    language = locale.split("_")[0].lower()

    if language == "en":
        return None

    translation_file = (
        TRANSLATIONS_DIR
        / f"power_{language}.qm"
    )

    if not translation_file.is_file():
        return None

    translator = QTranslator(app)

    if translator.load(str(translation_file)):
        app.installTranslator(translator)
        return translator

    return None


def main():
    app = QApplication(sys.argv)

    app.setApplicationName("Qutaq Power")
    app.setOrganizationName("Qutaq Linux")
    app.setDesktopFileName("qutaq-power")

    # Keep the translator alive for the lifetime of the application.
    translator = load_translations(app)

    window = QutaqPower()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()

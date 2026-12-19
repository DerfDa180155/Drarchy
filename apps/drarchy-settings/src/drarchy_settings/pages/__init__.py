from .appearance import AppearancePage
from .applications import ApplicationsPage
from .bluetooth import BluetoothPage
from .desktop import DesktopPage
from .displays import DisplaysPage
from .keyboard import KeyboardPage
from .mouse_touchpad import MouseTouchpadPage
from .network import NetworkPage
from .power import PowerPage
from .sound import SoundPage
from .status_bar import StatusBarPage
from .system_information import SystemInformationPage
from .updates import UpdatesPage

PAGE_GROUPS = (
    ("Personalization", (AppearancePage, DesktopPage, DisplaysPage)),
    ("Devices", (KeyboardPage, MouseTouchpadPage, NetworkPage, BluetoothPage, SoundPage)),
    ("System", (PowerPage, ApplicationsPage, StatusBarPage, UpdatesPage, SystemInformationPage)),
)

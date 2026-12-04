"""What the thank-you screen says as a print starts: only a USB customer is told to
take their drive out (most jobs come over Wi-Fi or email), and the title says it's
printing rather than thanking them for a print that hasn't come out yet."""
from unittest.mock import MagicMock

import pytest
from PyQt5.QtWidgets import QApplication

from screens.thank_you.model import ThankYouModel


@pytest.fixture(scope='module')
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def start(qapp):
    models = []

    def start(source):
        model = ThankYouModel()
        model.shown = []
        model.status_updated.connect(lambda title, text: model.shown.append((title, text)))
        main_app = MagicMock()
        main_app.current_print_job = {'items': [], 'payment_ref': "ref", 'source': source}
        model.on_enter(main_app)
        models.append(model)
        return model.shown[0]

    yield start
    for model in models:
        model.redirect_timer.stop()


@pytest.mark.parametrize("source", ["wifi", "email", "scanner", None])
def test_no_usb_line_unless_the_files_came_from_usb(start, source):
    assert start(source) == (ThankYouModel.PRINTING_TITLE, ThankYouModel.PROCESSING_LINE)


def test_a_usb_customer_is_told_to_take_the_drive_out(start):
    assert start("usb") == (ThankYouModel.PRINTING_TITLE, "You may now remove your USB.")

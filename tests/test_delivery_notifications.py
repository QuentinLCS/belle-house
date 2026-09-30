import sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import delivery_notifications as n
from test_desktop_delivery import Store

class NotificationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.store=Store(Path(self.tmp.name));self.cfg={'desktop_delivery':{'notifications':{'enabled':True}}}
    @patch.object(n,'submit',return_value='submitted_to_macos')
    def test_one_notification_per_batch_and_new_revision_notifies(self,send):
        self.assertEqual(n.notify_once(self.store,self.cfg,'one','t','m'),'submitted_to_macos')
        self.assertEqual(n.notify_once(self.store,self.cfg,'one','t','m'),'duplicate')
        n.notify_once(self.store,self.cfg,'two','t','m');self.assertEqual(send.call_count,2)
    @patch.object(n,'submit',side_effect=OSError('unavailable'))
    def test_failed_notification_does_not_break_upload_or_retry_every_minute(self,send):
        self.assertEqual(n.notify_once(self.store,self.cfg,'one','t','m'),'notification_failed')
        n.notify_once(self.store,self.cfg,'one','t','m');self.assertEqual(send.call_count,1)
    @patch.object(n,'submit')
    def test_disabled_sends_nothing(self,send):
        n.notify_once(self.store,{},'one','t','m');send.assert_not_called()
    @patch.object(n.subprocess,'run')
    def test_text_is_argument_not_executable_applescript(self,run):
        message='" & do shell script "bad"';n.submit('title',message)
        self.assertEqual(run.call_args.args[0][-1],message)
        self.assertNotIn(message,n.SCRIPT)

"""Regression fixture: slow model work must not stop real-time collection."""
import threading
import unittest
from unittest.mock import patch
from .. import api as service


class CollectorIsolationTest(unittest.TestCase):
    def test_slow_inference_does_not_block_four_telemetry_updates(self):
        started=threading.Event();release=threading.Event();collected=threading.Event()
        count=0
        def fake_call(url,payload=None,timeout=45):
            nonlocal count
            if url.startswith(service.ML):
                started.set();release.wait(4);return {'ready':False}
            count+=1
            if count>4:raise SystemExit
            if count==4:collected.set()
            # Synthetic test telemetry, never an experimental measurement.
            points=[dict(timestamp=100+count+i,rps=1,success_rps=1,error_rps=0,p95_ms=1) for i in range(12)]
            return dict(boot_id='test-boot',started_at=100,points=points,received_total=count,
                        success_total=count,failed_total=0,resources={'available':True,'test_sample':count})
        with patch.object(service,'call',fake_call):
            worker=threading.Thread(target=service.predict_pending,daemon=True)
            collector=threading.Thread(target=service.collect,daemon=True)
            worker.start();collector.start()
            try:
                self.assertTrue(started.wait(2),'Prediction did not start')
                self.assertTrue(collected.wait(2),'Telemetry waited for the blocked prediction')
                self.assertFalse(release.is_set())
                self.assertTrue(service.STATUS['connected'])
                self.assertEqual(service.RESOURCE_STATE['test_sample'],4)
            finally:
                release.set();collector.join(2)


if __name__=='__main__':unittest.main()

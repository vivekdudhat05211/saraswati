#!/usr/bin/env python3
"""Tiny local SMTP sink for the demo: saves every outgoing mail as /tmp/ie_mails/*.eml (port 1025)."""
import asyncore, os, smtpd, time, warnings
warnings.simplefilter('ignore')
os.makedirs('/tmp/ie_mails', exist_ok=True)
class Sink(smtpd.SMTPServer):
    def process_message(self, peer, mailfrom, rcpttos, data, **kw):
        with open('/tmp/ie_mails/%d.eml' % (time.time() * 1000), 'wb') as f:
            f.write(data if isinstance(data, bytes) else data.encode())
Sink(('127.0.0.1', 1025), None)
asyncore.loop()

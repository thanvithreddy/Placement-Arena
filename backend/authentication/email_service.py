import base64
import logging
import threading
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import requests
from django.conf import settings

logger = logging.getLogger(__name__)


def _get_gmail_access_token() -> str:
    """Exchange GMAIL_REFRESH_TOKEN for a short-lived Google OAuth2 access token via HTTPS."""
    client_id = getattr(settings, 'GOOGLE_CLIENT_ID', '')
    client_secret = getattr(settings, 'GOOGLE_CLIENT_SECRET', '')
    refresh_token = getattr(settings, 'GMAIL_REFRESH_TOKEN', '')
    if not (client_id and client_secret and refresh_token):
        raise ValueError('Google Gmail API credentials not configured.')

    resp = requests.post(
        'https://oauth2.googleapis.com/token',
        data={
            'client_id': client_id,
            'client_secret': client_secret,
            'refresh_token': refresh_token,
            'grant_type': 'refresh_token',
        },
        timeout=15,
    )
    resp.raise_for_status()
    token = resp.json().get('access_token')
    if not token:
        raise RuntimeError('Failed to obtain Gmail access token.')
    return token


def send_https_email(to_email: str, subject: str, html_body: str, text_body: str = '') -> bool:
    """
    Send an email over HTTPS using the Google Cloud Console Gmail API.
    Falls back to console logging in local dev if credentials are not configured.
    """
    sender = getattr(settings, 'GMAIL_SENDER_EMAIL', '')
    refresh_token = getattr(settings, 'GMAIL_REFRESH_TOKEN', '')

    if not (sender and refresh_token):
        logger.warning('[DEV EMAIL FALLBACK] To: %s | Subject: %s\n%s', to_email, subject, text_body or html_body)
        print(f'[DEV EMAIL FALLBACK] To: {to_email} | Subject: {subject}\n{text_body}')
        return False

    msg = MIMEMultipart('alternative')
    msg['To'] = to_email
    msg['From'] = f'Placement Arena <{sender}>'
    msg['Subject'] = subject
    if text_body:
        msg.attach(MIMEText(text_body, 'plain', 'utf-8'))
    msg.attach(MIMEText(html_body, 'html', 'utf-8'))

    raw_b64 = base64.urlsafe_b64encode(msg.as_bytes()).decode('utf-8')
    access_token = _get_gmail_access_token()
    resp = requests.post(
        'https://gmail.googleapis.com/gmail/v1/users/me/messages/send',
        headers={
            'Authorization': f'Bearer {access_token}',
            'Content-Type': 'application/json',
        },
        json={'raw': raw_b64},
        timeout=15,
    )
    resp.raise_for_status()
    return True


def send_otp_email(to_email: str, name: str, otp_code: str):
    """Send a 6-digit verification OTP email."""
    subject = f'{otp_code} is your Placement Arena verification code'
    text_body = (
        f'Hi {name},\n\n'
        f'Your 6-digit verification code for Placement Arena is: {otp_code}\n'
        f'This code expires in 10 minutes.\n\n'
        f'If you did not request this, you can safely ignore this email.'
    )
    html_body = f"""
    <div style="font-family:Inter,Arial,sans-serif;max-width:520px;margin:0 auto;padding:24px;background:#f8fafc;border-radius:16px;">
      <div style="background:#ffffff;border:1px solid #e2e8f0;border-radius:16px;padding:28px;">
        <h2 style="margin:0 0 8px;color:#0f172a;font-size:20px;">Verify your email address</h2>
        <p style="margin:0 0 20px;color:#475569;font-size:14px;line-height:1.6;">
          Hi <strong>{name}</strong>, enter this 6-digit code to verify your email and submit your registration for admin approval:
        </p>
        <div style="background:#eef2ff;border:1px solid #c7d2fe;border-radius:12px;padding:16px;text-align:center;margin-bottom:20px;">
          <span style="font-family:monospace;font-size:32px;font-weight:800;letter-spacing:8px;color:#3730a3;">{otp_code}</span>
        </div>
        <p style="margin:0;color:#64748b;font-size:12px;">
          This code expires in <strong>10 minutes</strong>. Do not share it with anyone.
        </p>
      </div>
    </div>
    """
    send_https_email(to_email, subject, html_body, text_body)


def send_approval_email_async(user):
    """Send an account-approved notification email in a background thread."""
    if not user.email:
        return

    def _task():
        try:
            name = user.display_name or user.username
            scope = f'{user.institution.name} (College ID: {user.institution.college_id})' if user.institution else 'Standalone Learner'
            subject = 'Your Placement Arena Account is Approved!'
            text_body = (
                f'Hi {name},\n\n'
                f'Great news! Your Placement Arena account (@{user.username}) has been approved.\n'
                f'Account Type: {scope}\n\n'
                f'You can now sign in and start your assessments.\n'
            )
            html_body = f"""
            <div style="font-family:Inter,Arial,sans-serif;max-width:520px;margin:0 auto;padding:24px;background:#f8fafc;border-radius:16px;">
              <div style="background:#ffffff;border:1px solid #e2e8f0;border-radius:16px;padding:28px;">
                <span style="display:inline-block;padding:4px 10px;border-radius:999px;background:#ecfdf5;color:#047857;font-size:11px;font-weight:700;text-transform:uppercase;">Account Approved</span>
                <h2 style="margin:12px 0 8px;color:#0f172a;font-size:20px;">Welcome to Placement Arena, {name}!</h2>
                <p style="margin:0 0 16px;color:#475569;font-size:14px;line-height:1.6;">
                  Your registration has been confirmed by the administrator. You can now sign in to take mock exams, solve coding problems, and practice in the AI Speaking Lab.
                </p>
                <div style="background:#f1f5f9;border-radius:12px;padding:14px;font-size:13px;color:#334155;margin-bottom:20px;">
                  <div><strong>Username:</strong> {user.username}</div>
                  <div><strong>Account Scope:</strong> {scope}</div>
                </div>
                <p style="margin:0;color:#64748b;font-size:12px;">
                  Placement Arena EdTech Pvt. Ltd. &bull; support@placementarena.in
                </p>
              </div>
            </div>
            """
            send_https_email(user.email, subject, html_body, text_body)
        except Exception as exc:
            logger.error('Failed to send approval email to %s: %s', user.email, exc)

    threading.Thread(target=_task, daemon=True).start()

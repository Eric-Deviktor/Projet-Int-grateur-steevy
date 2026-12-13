import logging
import threading

from django.core.mail import EmailMultiAlternatives
from django.conf import settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Severity colours
# ---------------------------------------------------------------------------
_SEVERITY_COLOR = {
    'high':   '#dc2626',
    'medium': '#f59e0b',
    'low':    '#3b82f6',
}

_ALERT_TYPE_FR = {
    'low_humidity':      'Humidité Sol basse',
    'high_humidity':     'Humidité Sol élevée',
    'low_air_humidity':  'Humidité Air basse',
    'high_air_humidity': 'Humidité Air élevée',
    'low_temperature':   'Température basse',
    'high_temperature':  'Température élevée',
    'low_co2':           'CO₂ bas',
    'high_co2':          'CO₂ élevé',
    'low_luminosity':    'Luminosité basse',
    'high_luminosity':   'Luminosité élevée',
    'low_water_level':   'Niveau d\'eau bas',
    'high_water_level':  'Niveau d\'eau élevé',
    'sensor_offline':    'Capteur hors ligne',
    'sensor_failure':    'Panne capteur',
    'actuator_failure':  'Défaut actionneur',
    'threshold_breach':  'Seuil dépassé',
}

_SEVERITY_FR = {
    'high':   'Critique',
    'medium': 'Modérée',
    'low':    'Faible',
}


# ---------------------------------------------------------------------------
# Base HTML layout
# ---------------------------------------------------------------------------
def _base_html(header_color: str, icon: str, title: str, body_rows: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0"/>
</head>
<body style="margin:0;padding:0;background:#f1f5f9;font-family:Arial,Helvetica,sans-serif;">
  <table width="100%" cellpadding="0" cellspacing="0" style="background:#f1f5f9;padding:32px 0;">
    <tr><td align="center">
      <table width="580" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:12px;overflow:hidden;box-shadow:0 4px 24px rgba(0,0,0,0.08);">

        <!-- Header -->
        <tr>
          <td style="background:{header_color};padding:28px 32px;">
            <table width="100%" cellpadding="0" cellspacing="0">
              <tr>
                <td>
                  <span style="font-size:28px;">{icon}</span>
                </td>
                <td style="padding-left:14px;">
                  <div style="color:#ffffff;font-size:11px;font-weight:700;letter-spacing:2px;text-transform:uppercase;opacity:0.85;">AgriSmart</div>
                  <div style="color:#ffffff;font-size:20px;font-weight:700;margin-top:2px;">{title}</div>
                </td>
              </tr>
            </table>
          </td>
        </tr>

        <!-- Body -->
        <tr>
          <td style="padding:32px;">
            <table width="100%" cellpadding="0" cellspacing="0"
                   style="border:1px solid #e2e8f0;border-radius:8px;overflow:hidden;">
              {body_rows}
            </table>
          </td>
        </tr>

        <!-- Footer -->
        <tr>
          <td style="background:#f8fafc;padding:16px 32px;border-top:1px solid #e2e8f0;text-align:center;">
            <span style="color:#94a3b8;font-size:12px;">
              AgriSmart — Système de surveillance agricole intelligent<br/>
              Ce message a été généré automatiquement, merci de ne pas y répondre.
            </span>
          </td>
        </tr>

      </table>
    </td></tr>
  </table>
</body>
</html>"""


def _row(label: str, value: str, bg: str = '#ffffff') -> str:
    return f"""
      <tr style="background:{bg};">
        <td style="padding:12px 16px;font-size:13px;font-weight:600;color:#64748b;
                   width:40%;border-bottom:1px solid #f1f5f9;">{label}</td>
        <td style="padding:12px 16px;font-size:13px;color:#1e293b;
                   border-bottom:1px solid #f1f5f9;">{value}</td>
      </tr>"""


def _badge(text: str, color: str) -> str:
    return (
        f'<span style="display:inline-block;padding:3px 10px;border-radius:999px;'
        f'font-size:12px;font-weight:700;color:#ffffff;background:{color};">{text}</span>'
    )


# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------
def _admin_emails() -> list[str]:
    """Return email addresses of all active admin users, plus ADMIN_EMAIL fallback."""
    from apps.users.models import User
    emails = [
        e for e in User.objects.filter(role=User.Role.ADMIN, is_active=True)
        .values_list('email', flat=True)
        if e and e.strip()
    ]
    fallback = getattr(settings, 'ADMIN_EMAIL', None)
    if fallback and fallback.strip() and fallback not in emails:
        emails.append(fallback)
    return emails


def _send(subject: str, html: str, plain: str):
    from django.db import connection
    try:
        recipients = _admin_emails()
        if not recipients:
            logger.warning('No admin recipients configured — email "%s" not sent.', subject)
            return
        try:
            msg = EmailMultiAlternatives(
                subject=subject,
                body=plain,
                from_email=settings.DEFAULT_FROM_EMAIL,
                to=recipients,
            )
            msg.attach_alternative(html, 'text/html')
            msg.send(fail_silently=False)
            logger.info('Admin email sent to %d recipient(s): %s', len(recipients), subject)
        except Exception as exc:
            logger.error('Failed to send admin email "%s": %s', subject, exc)
    finally:
        # Close DB connection to prevent connection pool exhaustion
        connection.close()


def _bg(i: int) -> str:
    return '#f8fafc' if i % 2 == 0 else '#ffffff'


def notify_alert(alert) -> None:
    """Send an HTML alert email to all active admin users."""

    color      = _SEVERITY_COLOR.get(alert.severity, '#64748b')
    type_fr    = _ALERT_TYPE_FR.get(alert.type, alert.type)
    sev_fr     = _SEVERITY_FR.get(alert.severity, alert.severity)
    sensor_name = alert.sensor.name if alert.sensor else 'N/A'
    location    = getattr(alert.sensor, 'location', None) or 'N/A'
    actuator    = alert.actuator.name if alert.actuator else 'N/A'
    triggered   = alert.triggered_at.strftime('%d/%m/%Y à %H:%M:%S') + ' UTC'

    rows = (
        _row('Type d\'alerte',  type_fr,                       _bg(0)) +
        _row('Sévérité',        _badge(sev_fr, color),         _bg(1)) +
        _row('Capteur',         sensor_name,                   _bg(2)) +
        _row('Localisation',    location,                      _bg(3)) +
        _row('Actionneur lié',  actuator,                      _bg(4)) +
        _row('Message système', alert.message,                 _bg(5)) +
        _row('Déclenché le',    triggered,                     _bg(6))
    )

    html  = _base_html(color, '⚠️', f'Alerte {sev_fr} — {type_fr}', rows)
    plain = (
        f'ALERTE {sev_fr.upper()} — {type_fr}\n\n'
        f'Capteur      : {sensor_name}\n'
        f'Localisation : {location}\n'
        f'Actionneur   : {actuator}\n'
        f'Message      : {alert.message}\n'
        f'Date         : {triggered}\n'
    )

    subject = f'[AgriSmart] Alerte {sev_fr} — {type_fr}'
    threading.Thread(target=_send, args=(subject, html, plain), daemon=True).start()


def notify_sensor_offline(sensor, status: str) -> None:
    """Send an HTML sensor-offline email to all active admin users."""

    status_fr   = 'Hors ligne' if status == 'offline' else 'Erreur'
    status_color = '#dc2626' if status == 'error' else '#f59e0b'
    location     = getattr(sensor, 'location', None) or 'N/A'

    rows = (
        _row('Capteur',      sensor.name,               _bg(0)) +
        _row('Type',         sensor.type,               _bg(1)) +
        _row('Statut',       _badge(status_fr, status_color), _bg(2)) +
        _row('Localisation', location,                  _bg(3))
    )

    html  = _base_html(status_color, '🔴', f'Capteur {status_fr} — {sensor.name}', rows)
    plain = (
        f'CAPTEUR {status_fr.upper()} : {sensor.name}\n\n'
        f'Type         : {sensor.type}\n'
        f'Localisation : {location}\n'
        f'Statut       : {status_fr}\n'
    )

    subject = f'[AgriSmart] Capteur {status_fr} — {sensor.name}'
    threading.Thread(target=_send, args=(subject, html, plain), daemon=True).start()


# ---------------------------------------------------------------------------
# User management notifications
# ---------------------------------------------------------------------------
_ROLE_FR = {
    'admin':  'Administrateur',
    'viewer': 'Observateur',
}
_LANG_FR = {
    'fr': 'Français',
    'en': 'English',
}


def _user_section(title: str, icon: str, user, offset: int = 0) -> str:
    """Build a labelled block of rows for a user (no password)."""
    role_fr = _ROLE_FR.get(user.role, user.role)
    lang_fr = _LANG_FR.get(user.language, user.language)
    active  = 'Actif' if user.is_active else 'Inactif'
    active_color = '#16a34a' if user.is_active else '#dc2626'

    header = f"""
      <tr>
        <td colspan="2" style="padding:10px 16px 6px;font-size:11px;font-weight:700;
            letter-spacing:1.5px;text-transform:uppercase;color:#64748b;
            background:#f8fafc;border-bottom:1px solid #e2e8f0;">
          {icon}&nbsp; {title}
        </td>
      </tr>"""

    rows = (
        header +
        _row('Identifiant',  user.username,               _bg(offset + 0)) +
        _row('Email',        user.email,                  _bg(offset + 1)) +
        _row('Rôle',         _badge(role_fr, '#0f172a'),  _bg(offset + 2)) +
        _row('Langue',       lang_fr,                     _bg(offset + 3)) +
        _row('Statut',       _badge(active, active_color), _bg(offset + 4))
    )
    return rows


def notify_user_created(new_user, admin) -> None:
    """Notify all admins when a new user account is created."""
    created_at = new_user.created_at.strftime('%d/%m/%Y à %H:%M:%S') + ' UTC'

    body_rows = (
        _user_section('Nouveau compte', '👤', new_user, offset=0) +
        _row('Créé le', created_at, _bg(5)) +
        _user_section('Effectué par', '🔑', admin, offset=6)
    )

    html  = _base_html('#16a34a', '✅', 'Nouveau compte utilisateur', body_rows)
    plain = (
        f'NOUVEAU COMPTE UTILISATEUR\n\n'
        f'--- Nouveau compte ---\n'
        f'Identifiant : {new_user.username}\n'
        f'Email       : {new_user.email}\n'
        f'Rôle        : {_ROLE_FR.get(new_user.role, new_user.role)}\n'
        f'Langue      : {_LANG_FR.get(new_user.language, new_user.language)}\n'
        f'Créé le     : {created_at}\n\n'
        f'--- Effectué par ---\n'
        f'Identifiant : {admin.username}\n'
        f'Email       : {admin.email}\n'
        f'Rôle        : {_ROLE_FR.get(admin.role, admin.role)}\n'
    )

    subject = f'[AgriSmart] Nouveau compte — {new_user.username}'
    threading.Thread(target=_send, args=(subject, html, plain), daemon=True).start()


def notify_user_updated(updated_user, admin, changed_fields: dict) -> None:
    """Notify all admins when a user account is modified."""
    updated_at = updated_user.updated_at.strftime('%d/%m/%Y à %H:%M:%S') + ' UTC'

    changes_rows = ''
    plain_changes = ''
    for i, (field, new_val) in enumerate(changed_fields.items()):
        label = {'role': 'Rôle', 'language': 'Langue', 'is_active': 'Statut',
                 'password_hash': 'Mot de passe'}.get(field, field)
        if field == 'role':
            display = _ROLE_FR.get(new_val, new_val)
        elif field == 'language':
            display = _LANG_FR.get(new_val, new_val)
        elif field == 'is_active':
            display = 'Actif' if new_val else 'Inactif'
        elif field == 'password_hash':
            display = '••••••••  (réinitialisé)'
        else:
            display = str(new_val)
        changes_rows += _row(label, display, _bg(i))
        plain_changes += f'{label:<15}: {display}\n'

    changes_section = f"""
      <tr>
        <td colspan="2" style="padding:10px 16px 6px;font-size:11px;font-weight:700;
            letter-spacing:1.5px;text-transform:uppercase;color:#64748b;
            background:#f8fafc;border-bottom:1px solid #e2e8f0;">
          ✏️&nbsp; Modifications apportées
        </td>
      </tr>""" + changes_rows

    offset = len(changed_fields)
    body_rows = (
        _user_section('Compte modifié', '👤', updated_user, offset=0) +
        _row('Modifié le', updated_at, _bg(5)) +
        changes_section +
        _user_section('Effectué par', '🔑', admin, offset=offset + 6)
    )

    html  = _base_html('#f59e0b', '✏️', 'Compte utilisateur modifié', body_rows)
    plain = (
        f'COMPTE UTILISATEUR MODIFIÉ\n\n'
        f'--- Compte modifié ---\n'
        f'Identifiant : {updated_user.username}\n'
        f'Email       : {updated_user.email}\n'
        f'Modifié le  : {updated_at}\n\n'
        f'--- Modifications ---\n'
        f'{plain_changes}\n'
        f'--- Effectué par ---\n'
        f'Identifiant : {admin.username}\n'
        f'Email       : {admin.email}\n'
        f'Rôle        : {_ROLE_FR.get(admin.role, admin.role)}\n'
    )

    subject = f'[AgriSmart] Compte modifié — {updated_user.username}'
    threading.Thread(target=_send, args=(subject, html, plain), daemon=True).start()

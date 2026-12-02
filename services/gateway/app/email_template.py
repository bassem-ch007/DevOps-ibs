# ruff: noqa: E501  (HTML email markup: long inline-style lines are intended)
"""User-facing "document ready" email (HTML + plain text).

No job id, file path or technical detail is shown to the user; no images or icons.
Table-based layout with inline styles so it renders the same in Gmail, Outlook and phones.
"""

from html import escape
from string import Template

_HTML = Template("""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>$subject</title>
</head>
<body style="margin:0;padding:0;background-color:#f3f4f6;">
<div style="display:none;max-height:0;overflow:hidden;opacity:0;">$preheader</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#f3f4f6;">
  <tr>
    <td align="center" style="padding:32px 16px;">
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:560px;background-color:#ffffff;border-radius:8px;">
        <tr>
          <td style="padding:28px 32px 8px 32px;font-family:Arial,Helvetica,sans-serif;font-size:20px;font-weight:bold;color:#111827;">
            $app_name
          </td>
        </tr>
        <tr>
          <td style="padding:8px 32px 0 32px;font-family:Arial,Helvetica,sans-serif;font-size:16px;line-height:24px;color:#374151;">
            <p style="margin:0 0 16px 0;">$greeting</p>
            <p style="margin:0 0 16px 0;">$headline</p>
            <p style="margin:0 0 16px 0;">You will find $pronoun attached to this email as <strong>result.md</strong>, a Markdown file that opens in any text editor or Markdown viewer.</p>
          </td>
        </tr>
        <tr>
          <td align="left" style="padding:8px 32px 24px 32px;">
            <table role="presentation" cellpadding="0" cellspacing="0" border="0">
              <tr>
                <td style="border-radius:6px;background-color:#111827;">
                  <a href="$app_url" style="display:inline-block;padding:12px 22px;font-family:Arial,Helvetica,sans-serif;font-size:15px;font-weight:bold;color:#ffffff;text-decoration:none;border-radius:6px;">Back to $app_name</a>
                </td>
              </tr>
            </table>
          </td>
        </tr>
        <tr>
          <td style="padding:0 32px 28px 32px;font-family:Arial,Helvetica,sans-serif;font-size:16px;line-height:24px;color:#374151;">
            <p style="margin:0 0 16px 0;">Thank you for using $app_name. We hope it saves you time, and we look forward to seeing you again for your next recording.</p>
            <p style="margin:0;">The $app_name team</p>
          </td>
        </tr>
        <tr>
          <td style="padding:16px 32px 24px 32px;border-top:1px solid #e5e7eb;font-family:Arial,Helvetica,sans-serif;font-size:12px;line-height:18px;color:#9ca3af;">
            You are receiving this email because you submitted a recording on $app_name.
          </td>
        </tr>
      </table>
    </td>
  </tr>
</table>
</body>
</html>
""")

_TEXT = Template("""$greeting

$headline

You will find $pronoun attached to this email as result.md, a Markdown file that opens in any text editor or Markdown viewer.

Back to $app_name: $app_url

Thank you for using $app_name. We hope it saves you time, and we look forward to seeing you again for your next recording.

The $app_name team

--
You are receiving this email because you submitted a recording on $app_name.
""")


def document_kind(render_type: str) -> tuple[str, str]:
    """("course notes", "are") or ("discussion summary", "is")."""
    if render_type == "course":
        return "course notes", "are"
    return "discussion summary", "is"


def subject(render_type: str) -> str:
    kind, verb = document_kind(render_type)
    return f"Your {kind} {verb} ready"


def render(render_type: str, full_name: str | None, app_name: str, app_url: str) -> tuple[str, str]:
    """Returns (plain_text, html) for the document-ready email."""
    kind, verb = document_kind(render_type)
    name = (full_name or "").strip()
    values = {
        "subject": subject(render_type),
        "greeting": f"Hello {name}," if name else "Hello,",
        "headline": f"Your {kind} {verb} ready.",
        "pronoun": "them" if verb == "are" else "it",
        "preheader": f"Your {kind} {verb} attached to this email.",
        "app_name": app_name,
        "app_url": app_url,
    }
    text = _TEXT.substitute(values)
    html = _HTML.substitute({key: escape(value, quote=True) for key, value in values.items()})
    return text, html

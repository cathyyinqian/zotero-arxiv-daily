from .protocol import Paper
import math
from html import escape
from urllib.parse import urlsplit


framework = """
<!DOCTYPE HTML>
<html>
<head>
  <style>
    .star-wrapper {
      font-size: 1.3em; /* 调整星星大小 */
      line-height: 1; /* 确保垂直对齐 */
      display: inline-flex;
      align-items: center; /* 保持对齐 */
    }
    .half-star {
      display: inline-block;
      width: 0.5em; /* 半颗星的宽度 */
      overflow: hidden;
      white-space: nowrap;
      vertical-align: middle;
    }
    .full-star {
      vertical-align: middle;
    }
  </style>
</head>
<body>

<div>
    __CONTENT__
</div>

<br><br>
<div>
To unsubscribe, remove your email in your Github Action setting.
</div>

</body>
</html>
"""

def get_empty_html():
  block_template = """
  <table border="0" cellpadding="0" cellspacing="0" width="100%" style="font-family: Arial, sans-serif; border: 1px solid #ddd; border-radius: 8px; padding: 16px; background-color: #f9f9f9;">
  <tr>
    <td style="font-size: 20px; font-weight: bold; color: #333;">
        今日无更新
        <div style="font-size: 14px; font-weight: normal; margin-top: 8px;">
          今日检查已完成，订阅范围内暂未发现新论文。
        </div>
    </td>
  </tr>
  </table>
  """
  return block_template

def pdf_link(url):
    if not url or any(char.isspace() or ord(char) < 32 or char == chr(92) for char in url):
        return ""
    try:
        parsed = urlsplit(url)
        if parsed.scheme not in {"https", "http"} or not parsed.hostname or parsed.username is not None:
            return ""
    except ValueError:
        return ""
    return f'<a href="{escape(url)}" style="font-weight:bold">PDF</a>'


def get_block_html(title, authors, rate, tldr, pdf_url, affiliations=None, *,
                   bilingual=False, title_zh=None, abstract_zh=None):
    title_html = escape(title or "")
    summary_html = escape(tldr or "")
    if bilingual:
        unavailable = "本次未能生成中文译文"
        title_html = (f'<div lang="zh-Hans">{escape(title_zh or unavailable)}</div>'
                      f'<div lang="en" style="font-size:16px">{title_html}</div>')
        summary_html = (f'<p lang="zh-Hans"><strong>中文摘要（机器翻译）</strong><br>'
                        f'{escape(abstract_zh or unavailable)}</p>'
                        f'<p lang="en"><strong>English abstract</strong><br>{summary_html}</p>')
    else:
        summary_html = "<strong>TLDR:</strong> " + summary_html
    block_template = """
    <table border="0" cellpadding="0" cellspacing="0" width="100%" style="font-family: Arial, sans-serif; border: 1px solid #ddd; border-radius: 8px; padding: 16px; background-color: #f9f9f9;">
    <tr>
        <td style="font-size: 20px; font-weight: bold; color: #333;">
            {title}
        </td>
    </tr>
    <tr>
        <td style="font-size: 14px; color: #666; padding: 8px 0;">
            {authors}
            <br>
            <i>{affiliations}</i>
        </td>
    </tr>
    <tr>
        <td style="font-size: 14px; color: #333; padding: 8px 0;">
            <strong>Relevance:</strong> {rate}
        </td>
    </tr>
    <tr>
        <td style="font-size: 14px; color: #333; padding: 8px 0;">
            {tldr}
        </td>
    </tr>

    <tr>
        <td style="padding: 8px 0;">
            {pdf_link}
        </td>
    </tr>
</table>
"""
    return block_template.format(title=title_html, authors=escape(authors), rate=escape(str(rate)),
                                 tldr=summary_html, pdf_link=pdf_link(pdf_url),
                                 affiliations=escape(affiliations or ""))

def get_stars(score:float):
    full_star = '<span class="full-star">⭐</span>'
    half_star = '<span class="half-star">⭐</span>'
    low = 6
    high = 8
    if score <= low:
        return ''
    elif score >= high:
        return full_star * 5
    else:
        interval = (high-low) / 10
        star_num = math.ceil((score-low) / interval)
        full_star_num = int(star_num/2)
        half_star_num = star_num - full_star_num * 2
        return '<div class="star-wrapper">'+full_star * full_star_num + half_star * half_star_num + '</div>'


def render_email(papers:list[Paper], *, bilingual=False) -> str:
    parts = []
    if len(papers) == 0 :
        return framework.replace('__CONTENT__', get_empty_html())
    
    for p in papers:
        #rate = get_stars(p.score)
        rate = round(p.score, 1) if p.score is not None else 'Unknown'
        author_list = [a for a in p.authors]
        num_authors = len(author_list)
        if num_authors <= 5:
            authors = ', '.join(author_list)
        else:
            authors = ', '.join(author_list[:3] + ['...'] + author_list[-2:])
        if p.affiliations is not None:
            affiliations = p.affiliations[:5]
            affiliations = ', '.join(affiliations)
            if len(p.affiliations) > 5:
                affiliations += ', ...'
        else:
            affiliations = 'Unknown Affiliation'
        parts.append(get_block_html(p.title, authors, rate, p.abstract if bilingual else p.tldr,
                                    p.pdf_url, affiliations, bilingual=bilingual,
                                    title_zh=p.title_zh, abstract_zh=p.abstract_zh))

    content = '<br>' + '</br><br>'.join(parts) + '</br>'
    return framework.replace('__CONTENT__', content)

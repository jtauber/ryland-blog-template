#!/usr/bin/env python3

import re
import unicodedata
from argparse import ArgumentParser
from datetime import datetime
from pathlib import Path
from typing import Dict, Any
from ryland import Ryland
from ryland.helpers import get_context
from ryland.tubes import load, markdown, project, excerpt, debug


# just to allow url_root to be set on command line
parser = ArgumentParser()
parser.add_argument("--url-root", default="/")
url_root = parser.parse_args().url_root


ryland = Ryland(__file__, url_root=url_root)

ryland.clear_output()

ryland.load_global("site", "site_data.yaml")


PANTRY_DIR = Path(__file__).parent / "pantry"

ryland.copy_to_output(PANTRY_DIR / "style.css")
ryland.add_hash("style.css")

ryland.render_template("404.html", "404.html")

POSTS_DIR = Path(__file__).parent / "posts"
PAGES_DIR = Path(__file__).parent / "pages"


def slugify(text: str) -> str:
    """The form of a title or tag used in its address: letters and digits (in
    any script), with a hyphen for each run of anything else. HTML tags and
    apostrophes are left out."""
    text = unicodedata.normalize("NFC", str(text).lower())
    text = re.sub(r"<[^>]+>|['’]", "", text)
    return re.sub(r"[\W_]+", "-", text).strip("-")


tags = {}


def collect_tags():
    def inner(ryland: Ryland, context: Dict[str, Any]) -> Dict[str, Any]:
        extra_context = {"tags": []}
        for tag in get_context("frontmatter.tags", [])(context):
            tag_details = tags.setdefault(
                tag,
                {
                    "tag": tag,
                    "url": f"/tag/{slugify(tag)}/",
                    "posts": [],
                },
            )
            tag_details["posts"].append(
                ryland.process(
                    context,
                    excerpt(),
                    project(["frontmatter", "url", "excerpt"]),
                )
            )
            extra_context["tags"].append(tag_details)

        return {**context, **extra_context}

    return inner


def calc_url():
    def inner(_: Ryland, context: Dict[str, Any]) -> Dict[str, Any]:
        date = get_context("frontmatter.date")(context)
        title = get_context("frontmatter.title")(context)
        slug = slugify(title)
        if date:
            url = f"/{date:%Y}/{date:%m}/{date:%d}/{slug}/"
            return {**context, "url": url}
        else:
            return context

    return inner


for page_file in PAGES_DIR.glob("*.md"):
    ryland.render(
        load(page_file),
        markdown(frontmatter=True),
        {"url": get_context("frontmatter.url", f"/{page_file.stem}/")},
        {"template_name": get_context("frontmatter.template_name", "page.html")},
    )

posts = sorted(
    [
        ryland.process(
            load(post_file),
            markdown(frontmatter=True),
            excerpt(),
            calc_url(),  # before collect_tags, which needs the URL
            collect_tags(),
        )
        for post_file in POSTS_DIR.glob("*.md")
    ],
    key=lambda post: post["url"],
    reverse=True,
)

for post in ryland.paginated(posts, fields=["url", "frontmatter"]):
    ryland.render(post, {"template_name": "post.html"})

tags_by_url = {}
for tag in tags.values():
    other = tags_by_url.setdefault(tag["url"], tag)
    if other is not tag:
        raise SystemExit(
            f"The tags {other['tag']!r} and {tag['tag']!r} have the same address, {tag['url']}"
        )
    tag["posts"].sort(key=lambda post: post["url"], reverse=True)
    ryland.render(tag, {"template_name": "tag.html"})

ryland.render_template("home.html", "index.html", {"posts": posts})

feed_output = ryland.global_context["site"]["feed_url"].lstrip("/")
ryland.render_template(
    "atom.xml",
    feed_output,
    {
        "posts": posts,
        "updated": max(
            (post["source_modified"] for post in posts), default=datetime.now()
        ),
    },
)

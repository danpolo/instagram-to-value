"""Dan's decisions on listed posts: try, save or skip.

A decided post is not researched, sends no result and its tools are not proposed. The videos a
"try" or "save" post refers to are still followed; a skipped post's are not.

    <post address> try|save|skip|clear      # one per line; "#" starts a comment line
"""
from itv.records import parse_post_url, utc_iso

NAMESPACE = "decisions"
CHOICES = ("try", "save", "skip")
CLEAR = "clear"
# How the one-off script of 2026-12-24 marked posts, before there was a command.
_EARLIER_SKIP = "Dan skipped it"


class BadLine(ValueError):
    pass


def of(registry, post_id):
    """"try", "save", "skip" or None."""
    stored = registry.get_state(NAMESPACE, str(post_id))
    if stored:
        return stored["decision"]
    post = registry.get_post(post_id)
    return "skip" if post and post["disposition_reason"].startswith(_EARLIER_SKIP) else None


def at(registry, post_id):
    """When the post's stored decision was made, or ""."""
    stored = registry.get_state(NAMESPACE, str(post_id))
    return stored["at"] if stored and stored["decision"] else ""


def decided(registry):
    """{post id: decision}."""
    with registry.transaction() as conn:
        ids = [row[0] for row in conn.execute(
            "SELECT id FROM post WHERE disposition_reason LIKE ? UNION SELECT CAST(key AS INTEGER)"
            " FROM lane_state WHERE namespace = ?", (_EARLIER_SKIP + "%", NAMESPACE))]
    return {post_id: choice for post_id in ids if (choice := of(registry, post_id))}


def parse(text):
    """[(PostKey, choice)]; BadLine names the first line that is not one, so nothing is half done."""
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        words = line.split()
        if not words or words[0].startswith("#"):
            continue
        key = parse_post_url(words[0]) if len(words) == 2 else None
        if not key or words[1].lower() not in (*CHOICES, CLEAR):
            raise BadLine(f"line {number} is not '<post address> {'|'.join((*CHOICES, CLEAR))}'")
        found.append((key, words[1].lower()))
    return found


def record(registry, entries, *, now=None, reopen=None):
    """Store parsed entries together. Returns ({choice: count}, [addresses of unknown posts]).

    Clearing an earlier-style skip also empties the disposition that held it, then calls
    `reopen(post id)` in the same transaction.
    """
    counts, unknown = {}, []
    with registry.transaction():
        for key, choice in entries:
            post = registry.find_post(key)
            if not post:
                unknown.append(key.canonical_url)
                continue
            # A cleared decision is stored too, or an earlier skip would come back.
            registry.set_state(NAMESPACE, str(post["id"]), {
                "decision": None if choice == CLEAR else choice, "at": utc_iso(now)})
            if choice == CLEAR and registry.get_post(post["id"])["disposition_reason"].startswith(
                    _EARLIER_SKIP):
                registry.set_disposition(post["id"], None)
                if reopen:
                    reopen(post["id"])
            counts[choice] = counts.get(choice, 0) + 1
    return counts, unknown

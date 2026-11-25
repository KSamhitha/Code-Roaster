def add_tag(tag, tags=[]):
    """Return the tag list with `tag` added."""
    tags.append(tag)
    return tags


def count_tags(tags):
    return len([t for t in tags if t != None])

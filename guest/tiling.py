"""Arranging windows: one set of moves for the user's mouse, for their keys, and for Claude. Windows are named by their id in i3, or 0 for the one in front."""
import json
import subprocess


def say(command):
    out = subprocess.run(["i3-msg", command], capture_output=True, text=True).stdout
    try:
        return all(r.get("success") for r in json.loads(out))
    except ValueError:
        return False


def paths(id=0, x=0):
    """The way down to a window, from the root to itself: found by its id in i3, its X id, or else because it is in front."""
    def walk(node, up):
        way = [*up, node]
        if node["id"] == id or x and node.get("window") == x or not id and not x and node["focused"]:
            return way
        for child in node["nodes"] + node["floating_nodes"]:
            found = walk(child, way)
            if found:
                return found
    return walk(json.loads(subprocess.run(["i3-msg", "-t", "get_tree"], capture_output=True, text=True).stdout), []) or []


def shared(way):
    """The nearest level at which it has neighbours: (what lies on that level, the one that holds them all), or None."""
    for parent, child in reversed(list(zip(way, way[1:]))):
        if parent["type"] not in ("con", "workspace"):
            return None
        if len(parent["nodes"]) > 1 and child in parent["nodes"]:
            return child, parent
    return None


def flip(id=0):
    """Side by side becomes one above the other, and back."""
    level = shared(paths(id))
    return bool(level) and say(f"[con_id={level[0]['id']}] layout {'splitv' if level[1]['layout'] == 'splith' else 'splith'}")


def even(id=0):
    """All windows on the desk get the same room as their neighbours."""
    desk = next((n for n in paths(id) if n["type"] == "workspace"), None)

    def level(node):
        n = len(node["nodes"])
        if n > 1 and node["layout"] in ("splith", "splitv"):
            for child in node["nodes"][:-1] * 2:  # each change takes from the others, so once more
                say(f"[con_id={child['id']}] resize set {'width' if node['layout'] == 'splith' else 'height'} {round(100 / n)} ppt")
        for child in node["nodes"]:
            level(child)
    if desk:
        level(desk)
    return bool(desk)


def away(id=0):
    """Out of the way, as with the yellow button: it stays open, in the dock. The desk it came from is noted on the window itself."""
    way = paths(id)
    desk = next((n["name"] for n in way if n["type"] == "workspace"), "")
    if not desk or desk in ("away", "quiet"):
        return False
    id = way[-1]["id"]
    return say(f"[con_id={id}] fullscreen disable") and say(f'[con_id={id}] mark --add "_from:{desk}:{id}"') and say(f"[con_id={id}] move container to workspace away")


def back(id):
    """Bring it back to the desk it came from, or to a new one if that is gone, and to the front."""
    way = paths(id)
    if not way:
        return False
    tree = way[0]
    desks = [w["name"] for out in tree["nodes"] for c in out["nodes"] if c["type"] == "con" for w in c["nodes"] if w["type"] == "workspace" and w["nodes"]]
    mark = next((m for m in way[-1].get("marks", []) if m.startswith("_from:")), "")
    desk = mark.split(":")[1] if mark else ""
    if desk not in desks or desk in ("away", "quiet"):
        desk = next(str(n) for n in range(2, 99) if str(n) not in desks)
    if mark:
        say(f'unmark "{mark}"')
    return say(f'[con_id={id}] move container to workspace "{desk}"') and say(f'workspace "{desk}"') and say(f"[con_id={id}] focus")


def swap(id, other):
    return id != other and say(f"[con_id={id}] swap container with con_id {other}")


def place(id, other, side="right"):
    """Put a window left or right of another one, above or below it: the two share the room the other had. It may come from another desk."""
    if id == other:
        return False
    done = say(f"[con_id={other}] split {'h' if side in ('left', 'right') else 'v'}") and say(f"[con_id={other}] mark --add _spot") and say(f"[con_id={id}] move container to mark _spot")
    say("unmark _spot")
    if done and side in ("left", "above"):
        swap(id, other)
    return done and say(f"[con_id={id}] focus")


def size(id, width=0, height=0):
    """Its share, in percent, of the room it has with its neighbours."""
    return all(say(f"[con_id={id}] resize set {way} {max(10, min(90, share))} ppt") for way, share in (("width", width), ("height", height)) if share)

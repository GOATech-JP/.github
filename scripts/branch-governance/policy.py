"""Parse the shared v2 policy; stable GitHub IDs decide actor/author exemptions."""
from dataclasses import dataclass, field
from pathlib import Path
import re

INTEGRATION_BRANCHES = {"main", "develop", "staging", "change-requests"}
POLICY_PATH = Path(__file__).resolve().parents[2] / "hooks" / "branch-governance-policy.txt"
LOGIN = re.compile(r"[A-Za-z0-9-]+")


class PolicyError(Exception):
    pass


@dataclass(frozen=True)
class Rule:
    direct: tuple = ()
    reviewers: int = 0
    approvals: int = 0
    exempt: tuple = ()
    route: dict = field(default_factory=dict)
    mode: str = "any"

    def auto_reviewers(self, actor):
        if actor in self.exempt:
            return ()
        return tuple(u for u in self.route.get(actor, self.route.get("*", ())) if u != actor)

    def requirements(self, actor):
        if actor in self.exempt:
            return 0, 0, ()
        named = self.auto_reviewers(actor) if self.mode == "all-routed" else ()
        return max(self.reviewers, len(named)), max(self.approvals, len(named)), named


@dataclass
class Policy:
    ids: dict
    rules: dict

    def actor(self, user):
        if isinstance(user, dict) and type(user.get("id")) is int:
            return self.ids.get(user["id"])
        return None

    def rule(self, repo, branch):
        return self.rules.get((repo.lower(), branch), Rule())

    def direct_allowed(self, repo, branch, sender):
        rule = self.rule(repo, branch)
        return "*" in rule.direct or self.actor(sender) in rule.direct


def load_policy(path=None):
    try:
        lines = Path(path or POLICY_PATH).read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise PolicyError("共通ポリシーを読み込めません") from exc
    users, raw, version = {}, [], None
    for n, line in enumerate(lines, 1):
        parts = line.split()
        if not parts or parts[0].startswith("#"):
            continue
        if parts == ["version", "2"] and version is None:
            version = 2
        elif (len(parts) == 3 and parts[0] == "user" and LOGIN.fullmatch(parts[1])
              and parts[2].isdigit() and int(parts[2]) > 0):
            login, uid = parts[1].lower(), int(parts[2])
            if login in users or uid in users.values():
                raise PolicyError(f"ポリシーのユーザー重複: {n}")
            users[login] = uid
        elif len(parts) == 9 and parts[0] == "rule":
            raw.append((n, parts[1:]))
        else:
            raise PolicyError(f"ポリシーの形式不正: {n}")
    if version != 2 or not users or not raw:
        raise PolicyError("ポリシーのバージョンまたはデータが不正です")

    def names(value, *, delimiter=",", star=False):
        if value == "-":
            return ()
        values = tuple(x.lower() for x in value.split(delimiter))
        if star and values == ("*",):
            return values
        if len(set(values)) != len(values) or any(x not in users for x in values):
            raise PolicyError(f"未登録または重複したユーザー: {value}")
        return values

    rules = {}
    for n, (repo, branch, direct, reviewer, approval, exempt, routing, mode) in raw:
        key = (repo.lower(), branch)
        if (key in rules or not re.fullmatch(r"GOATech-JP/[A-Za-z0-9_.-]+", repo, re.I)
                or branch not in INTEGRATION_BRANCHES or not reviewer.isdigit()
                or not approval.isdigit() or int(reviewer) > 10 or int(approval) > 10
                or int(approval) > int(reviewer) or mode not in {"any", "all-routed"}):
            raise PolicyError(f"不正または重複したルール: {n}")
        routes = {}
        if routing != "-":
            for entry in routing.split(";"):
                if entry.count("=") != 1:
                    raise PolicyError(f"自動指定の形式不正: {n}")
                author, target = entry.lower().split("=")
                if (author != "*" and author not in users) or author in routes:
                    raise PolicyError(f"自動指定の作成者不正: {n}")
                routes[author] = names(target, delimiter="+")
                if not routes[author] or author in routes[author]:
                    raise PolicyError(f"自己レビューまたは対象なし: {n}")
        if mode == "all-routed" and ("*" not in routes or not int(approval)):
            raise PolicyError(f"両名承認には既定の自動指定が必要: {n}")
        # A wildcard route may not route a reviewer to themselves unless an explicit override/exemption exists.
        exempt_names = names(exempt)
        for target in routes.get("*", ()):
            if target not in routes and target not in exempt_names:
                raise PolicyError(f"既定ルートの自己レビュー未処理: {n}")
        rules[key] = Rule(names(direct, star=True), int(reviewer), int(approval),
                          exempt_names, routes, mode)
    return Policy({uid: login for login, uid in users.items()}, rules)

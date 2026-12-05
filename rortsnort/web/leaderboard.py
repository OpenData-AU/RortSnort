"""Grant rankings by the incumbent House member and the recipient's division."""
from __future__ import annotations

from dataclasses import dataclass, field

from .electorates import LOCATION, LOCATION_STATE, division_directory

METRICS = {
    "value": "Total grant value",
    "count": "Number of grants",
    "largest": "Largest individual grant",
}


@dataclass
class GrantTotals:
    name: str
    count: int = 0
    value: float | None = None
    largest: float | None = None
    largest_id: str = ""
    largest_recipient: str | None = None
    seats: set[tuple[str, str]] = field(default_factory=set)

    def add(self, grant_id: str, value: float | None, recipient: str | None) -> None:
        self.count += 1
        if value is None:
            return
        self.value = (self.value or 0.0) + value
        if self.largest is None or value > self.largest or (value == self.largest and grant_id < self.largest_id):
            self.largest = value
            self.largest_id = grant_id
            self.largest_recipient = recipient


def grant_totals(con):
    directory = {(r["name"].casefold(), r["state"]): r["name"] for r in division_directory(con)}
    members = {}
    electorates = {}
    for grant_id, value, recipient, electorate, state, phid, member in con.execute(f"""
        SELECT g.ga_id, g.total_value, g.recipient_name, al.electorate, upper({LOCATION_STATE}),
               am.phid, coalesce(p.display_name, am.member_name)
        {LOCATION}
        JOIN grant_awards g ON g.ga_id=al.award_id
        LEFT JOIN award_member am ON am.kind=al.kind AND am.award_id=al.award_id
        LEFT JOIN people p ON p.phid=am.phid
        WHERE al.kind='grant' AND al.electorate <> ''
    """):
        name_key = electorate.casefold()
        seat = (directory.get((name_key, state), electorate), state or "")
        if seat not in electorates:
            electorates[seat] = GrantTotals(seat[0], seats={seat})
        electorates[seat].add(grant_id, value, recipient)
        if phid and member:
            if phid not in members:
                members[phid] = GrantTotals(member)
            totals = members[phid]
            totals.seats.add(seat)
            totals.add(grant_id, value, recipient)

    return list(members.values()), list(electorates.values())


def rank(totals, metric):
    def measure(row):
        value = getattr(row, metric)
        return round(value, 2) if value is not None else None

    def order(row):
        amount = measure(row)
        return amount is None, -(amount or 0), row.name.casefold(), sorted(row.seats)

    last = None
    for position, row in enumerate(sorted(totals, key=order), 1):
        amount = measure(row)
        if position == 1 or amount != last:
            rank_number = position
        yield rank_number if amount is not None else None, row
        last = amount

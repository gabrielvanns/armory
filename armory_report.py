#!/usr/bin/env python3
"""Gera relatório de empréstimos da armory da facção no Torn."""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen


@dataclass
class ArmoryItem:
    item_id: str
    item_name: str
    quantity: int
    loaned_to_ids: list[int]


def fetch_json(url: str) -> dict[str, Any]:
    try:
        with urlopen(url) as response:
            return json.load(response)
    except HTTPError as exc:
        raise RuntimeError(f"Erro HTTP ao consultar API ({exc.code}): {url}") from exc
    except URLError as exc:
        raise RuntimeError(f"Erro de rede ao consultar API: {url}") from exc


def parse_members(payload: dict[str, Any]) -> dict[int, str]:
    members = payload.get("members")
    if not members:
        return {}

    parsed: dict[int, str] = {}
    if isinstance(members, list):
        for member in members:
            if not isinstance(member, dict):
                continue
            member_id = member.get("id")
            name = member.get("name")
            if member_id is None or name is None:
                continue
            parsed[int(member_id)] = str(name)
    elif isinstance(members, dict):
        for key, member_data in members.items():
            if not isinstance(member_data, dict):
                continue
            name = member_data.get("name")
            member_id = member_data.get("id", key)
            if name is None:
                continue
            parsed[int(member_id)] = str(name)

    return parsed


def _normalize_loaned_to(value: Any) -> list[int]:
    if value is None:
        return []
    if isinstance(value, int):
        return [value]
    if isinstance(value, str) and value.isdigit():
        return [int(value)]
    if isinstance(value, list):
        ids = []
        for element in value:
            if isinstance(element, int):
                ids.append(element)
            elif isinstance(element, str) and element.isdigit():
                ids.append(int(element))
            elif isinstance(element, dict):
                nested_id = element.get("id")
                if isinstance(nested_id, int):
                    ids.append(nested_id)
                elif isinstance(nested_id, str) and nested_id.isdigit():
                    ids.append(int(nested_id))
        return ids
    if isinstance(value, dict):
        ids = []
        for key, nested in value.items():
            if isinstance(nested, dict) and "id" in nested:
                nested_id = nested.get("id")
                if isinstance(nested_id, int):
                    ids.append(nested_id)
                elif isinstance(nested_id, str) and nested_id.isdigit():
                    ids.append(int(nested_id))
            elif isinstance(key, str) and key.isdigit():
                ids.append(int(key))
        return ids
    return []


def parse_armory(payload: dict[str, Any]) -> list[ArmoryItem]:
    armor = payload.get("armor") or []
    items: list[ArmoryItem] = []

    if isinstance(armor, dict):
        iterable = armor.items()
    else:
        iterable = enumerate(armor)

    for key, raw_item in iterable:
        if not isinstance(raw_item, dict):
            continue

        item_id = str(raw_item.get("id", key))
        item_name = str(raw_item.get("name", f"Item {item_id}"))
        quantity = int(raw_item.get("quantity", raw_item.get("available", 1)) or 1)
        loaned_to_ids = _normalize_loaned_to(raw_item.get("loaned_to"))

        items.append(
            ArmoryItem(
                item_id=item_id,
                item_name=item_name,
                quantity=quantity,
                loaned_to_ids=loaned_to_ids,
            )
        )

    return items


def build_report(items: list[ArmoryItem], member_names: dict[int, str]) -> dict[str, Any]:
    by_member: dict[str, list[str]] = defaultdict(list)
    items_with_holders: list[dict[str, Any]] = []

    for item in items:
        holder_names: list[str] = []
        for member_id in item.loaned_to_ids:
            name = member_names.get(member_id, f"ID {member_id} (fora da facção?)")
            holder_names.append(name)
            by_member[name].append(item.item_name)

        items_with_holders.append(
            {
                "item_id": item.item_id,
                "item_name": item.item_name,
                "quantity": item.quantity,
                "loaned_to": holder_names,
            }
        )

    total_item_units = sum(item.quantity for item in items)
    total_item_types = len(items)

    return {
        "summary": {
            "total_item_types": total_item_types,
            "total_item_units": total_item_units,
            "members_with_loans": len(by_member),
        },
        "items": items_with_holders,
        "members": [
            {"name": member_name, "items_in_loan": member_items}
            for member_name, member_items in sorted(by_member.items())
        ],
    }


def format_text_report(report: dict[str, Any]) -> str:
    lines = []
    summary = report["summary"]
    lines.append("=== RELATÓRIO DA ARMORY ===")
    lines.append(f"Tipos de item: {summary['total_item_types']}")
    lines.append(f"Total de unidades: {summary['total_item_units']}")
    lines.append(f"Membros com empréstimos: {summary['members_with_loans']}")
    lines.append("")

    lines.append("-- Itens e quem está com empréstimo --")
    for item in report["items"]:
        holders = ", ".join(item["loaned_to"]) if item["loaned_to"] else "ninguém"
        lines.append(f"* {item['item_name']} (x{item['quantity']}): {holders}")

    lines.append("")
    lines.append("-- Membros e itens emprestados --")
    for member in report["members"]:
        item_list = ", ".join(member["items_in_loan"]) if member["items_in_loan"] else "nenhum"
        lines.append(f"* {member['name']}: {item_list}")

    return "\n".join(lines)


def build_url(base: str, params: dict[str, Any]) -> str:
    return f"{base}?{urlencode(params)}"


def main() -> int:
    parser = argparse.ArgumentParser(description="Relatório de itens da armory (Torn API)")
    parser.add_argument("--faction-id", default="47676", help="ID da facção")
    parser.add_argument("--api-key", required=True, help="Chave da API do Torn")
    parser.add_argument(
        "--output-json",
        default="armory_report.json",
        help="Arquivo JSON de saída (default: armory_report.json)",
    )
    args = parser.parse_args()

    members_url = build_url(
        f"https://api.torn.com/v2/faction/{args.faction_id}/members",
        {"striptags": "true", "key": args.api_key},
    )
    armory_url = build_url(
        f"https://api.torn.com/faction/{args.faction_id}",
        {"selections": "armor", "key": args.api_key},
    )

    members_payload = fetch_json(members_url)
    armory_payload = fetch_json(armory_url)

    member_names = parse_members(members_payload)
    items = parse_armory(armory_payload)
    report = build_report(items, member_names)

    with open(args.output_json, "w", encoding="utf-8") as file:
        json.dump(report, file, ensure_ascii=False, indent=2)

    print(format_text_report(report))
    print(f"\nJSON salvo em: {args.output_json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

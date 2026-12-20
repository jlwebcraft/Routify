"""Pure, headless-safe callbacks for scenario and DSA demonstrations."""
from __future__ import annotations

from typing import Any

from routify.analytics import WhatIfSimulator
from routify.engine.scoring import JourneyScorer, PreferenceWeights
from routify.dsa import (AVLTree, BinarySearchTree, CircularLinkedList,
                         CircularQueue, DoublyLinkedList, SinglyLinkedList)


def run_headway_scenario(timetables: tuple[Any, ...], reduction_pct: float):
    """Run a deterministic headway scenario against supplied source records."""
    if not timetables:
        raise ValueError("Timetable source records are required.")
    return WhatIfSimulator.reduce_headways(timetables, reduction_pct)


def run_walking_radius_scenario(directory: Any, stop_id: str, radius_m: float):
    """Return geographic candidates; this does not create pedestrian links."""
    return WhatIfSimulator.walking_radius(directory, stop_id, scenario_radius_m=radius_m)


def run_preference_scenario(journeys: tuple[Any, ...], profile: str, timetables: tuple[Any, ...] = ()):
    return WhatIfSimulator.preference_profile(journeys, profile, timetables=timetables)


def run_custom_weights_scenario(journeys: tuple[Any, ...], *, duration: float, cost: float,
                                walking: float, transfers: float, stability: float,
                                timetables: tuple[Any, ...] = ()):
    """Rank supplied plans with explicit weights through the Phase 6 scorer."""
    weights = PreferenceWeights(duration=duration, cost=cost, walking=walking,
                                transfers=transfers, stability=stability)
    return JourneyScorer(weights).rank(journeys, timetables=timetables)


def run_dsa_demos(values: tuple[int, ...] = (8, 3, 10, 1, 6)) -> dict[str, Any]:
    """Exercise the six Category B structures and return inspectable snapshots."""
    queue = CircularQueue(max(1, len(values)))
    for value in values:
        queue.enqueue(value)
    singly, doubly, circular = SinglyLinkedList(), DoublyLinkedList(), CircularLinkedList()
    bst, avl = BinarySearchTree(), AVLTree()
    for value in values:
        singly.append(value); doubly.append(value); circular.append(value)
        bst.insert(value, value); avl.insert(value, value)
    return {"CircularQueue": tuple(queue), "SinglyLinkedList": tuple(singly),
            "DoublyLinkedList": tuple(doubly), "CircularLinkedList": tuple(circular),
            "BinarySearchTree": tuple(bst.in_order_traversal()),
            "AVLTree": tuple(avl.in_order_traversal()),
            "BST_height": bst.height(), "AVL_height": avl.height()}

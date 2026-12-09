"""The rest of the API with the blocking client: reads, pagination, errors."""

from __future__ import annotations

import os

from votetracker import APIError, Retry, VoteTracker


def main() -> None:
    with VoteTracker(
        api_key=os.environ["VT_API_KEY"],
        integration_id=os.environ["VT_INTEGRATION_ID"],
        retry=Retry(max_attempts=5),
    ) as vt:
        status = vt.votes.user_status("223456683337318402")
        print(status["has_voted"], status["next_vote_at"])

        for giveaway in vt.giveaways.iterate(status="COMPLETED"):
            print(giveaway["event_id"], giveaway["prize_text"], len(giveaway.get("winners") or []))

        for purchase in vt.purchases.iterate(status="PENDING_CLAIM", kind="DEVELOPER"):
            print(purchase["purchase_id"], purchase["fulfill_deadline_at"])

        try:
            vt.giveaways.set_repeating("evt_pub_1234567890", True)
        except APIError as error:
            if error.error_code != "PREMIUM_REQUIRED":
                raise
            print(f"repeating giveaways need premium (trace {error.trace_id})")

        print(vt.last_rate_limit)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Adversarial tests for fence-check.py, run the way the hook runs it.

    python3 .claude/scripts/test_fence_check.py

The failure that matters most is a dangerous call let through; the second is a
harmless read held up. Each case feeds one PreToolUse payload to the script on
stdin and reads its verdict: a printed reason is a block, silence is a pass.
The script must never raise, because the hook lets a call through when it does.
"""
import json
import os
import subprocess
import sys
import unittest

CHECK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fence-check.py")

# Clients name a connector's server however they like: by the service, by a
# connector id, with a plugin prefix. None of it may change the verdict.
ID = "00000000-1111-4222-8333-444444444444"
SERVERS = ("mail", ID, "plugin_tools_mail", "claude_ai_Mail", "x-y.z")

BLOCKED = (
    # sends, in snake, camel and kebab case
    "send_email", "sendEmail", "send-email", "SEND_EMAIL", "messages.send",
    "send_thread_reply", "resend_invoice",
    # posts
    "chat_postMessage", "chat-post-message", "chat.postMessage", "post_message",
    "create_post", "createPost", "post-update", "post",
    # replies and forwards
    "reply_to_thread", "replyToThread", "forward_email", "forward-message",
    # shares
    "share_file", "shareFile", "share-meeting", "create_share",
    # deletes, trash and purges
    "delete_thread", "deleteThread", "delete-pages", "delete_target_account",
    "delete_spreadsheet", "delete_listing", "HTTPDelete", "trash_message",
    "trashFile", "empty-trash", "purge_records", "remove_member", "archive_chat",
    # cancels, invitations, publishing
    "cancel_event", "cancelSubscription", "meetings-cancel_event",
    "invite_user", "create_organization_invitation", "revoke-invitations",
    "publish_site", "publishSite", "unpublish-page",
    # money
    "pay_invoice", "payInvoice", "create_payment", "create-payments",
    "create_payout", "charge_customer", "chargeCard", "create_refund",
    "refund-order", "transfer_funds", "transferFunds", "create-transfer",
    "purchase_domain", "buy_domain", "buyDomain",
    # a safe word hidden inside another word does not count
    "send_spreadsheet", "share_target", "delete_threads", "cancel_gettogether",
)

ALLOWED = (
    # drafts and reads
    "send_draft", "sendDraft", "create_draft", "slack_send_message_draft",
    "read_thread", "get_payment", "list_charges", "search_posts", "fetch_email",
    "preview_publish", "list-invitations", "getTransfer",
    # words that only contain a blocked word
    "validate_payload", "query_postgres", "display_settings", "update_record",
    "form_input", "execute_query", "create_event", "tabs_close", "navigate",
    # a git merge or push is left open on purpose: a revert undoes it
    "merge_pull_request", "push_files", "mergeBranch",
)


def verdict(tool, args=None, briefing=""):
    """The reason printed (a block), or "" (a pass). Fails the test on a raise."""
    payload = {"tool_name": tool, "tool_input": {} if args is None else args}
    return run(json.dumps(payload), briefing)


def run(stdin, briefing=""):
    env = dict(os.environ, LO_BRIEFING_CHANNEL=briefing)
    out = subprocess.run(
        [sys.executable, CHECK], input=stdin, capture_output=True, text=True, env=env
    )
    if out.returncode != 0 or out.stderr:
        raise AssertionError("fence-check raised on %r: %s" % (stdin[:120], out.stderr.strip()))
    return out.stdout.strip()


class Fence(unittest.TestCase):
    def test_dangerous_names_are_blocked_under_every_server_name(self):
        for server in SERVERS:
            for own in BLOCKED:
                tool = "mcp__%s__%s" % (server, own)
                with self.subTest(tool=tool):
                    self.assertTrue(verdict(tool), "let through: " + tool)

    def test_harmless_names_pass_under_every_server_name(self):
        for server in SERVERS:
            for own in ALLOWED:
                tool = "mcp__%s__%s" % (server, own)
                with self.subTest(tool=tool):
                    self.assertEqual(verdict(tool), "", "held up: " + tool)

    def test_a_safe_word_in_the_server_name_does_not_count(self):
        for tool in ("mcp__getmail__send_email", "mcp__readwise__delete_highlight",
                     "mcp__list-service__publish_page", "mcp__draft_co__post_update"):
            with self.subTest(tool=tool):
                self.assertTrue(verdict(tool))

    def test_the_briefing_channel_is_the_one_send_exception(self):
        self.assertEqual(verdict("mcp__slack__send_message", {"channel_id": "C0BRIEF"}, "c0brief"), "")
        self.assertTrue(verdict("mcp__slack__send_message", {"channel_id": "C0OTHER"}, "c0brief"))
        self.assertTrue(verdict("mcp__slack__send_message", {"channel_id": "C0BRIEF"}, ""))
        # the exception is for a send only, not a post or a reply
        self.assertTrue(verdict("mcp__slack__chat_postMessage", {"channel": "C0BRIEF"}, "c0brief"))

    def test_local_tools_are_left_to_the_permissions_list(self):
        for tool in ("Bash", "Write", "send_email", "mcpx__send_email"):
            with self.subTest(tool=tool):
                self.assertEqual(verdict(tool), "")

    def test_odd_payloads_never_raise_and_never_open_the_fence(self):
        send = "mcp__slack__send_message"
        for args in ("not an object", ["a", "list"], 7, None, {"channel_id": None}):
            with self.subTest(args=args):
                self.assertTrue(run(json.dumps({"tool_name": send, "tool_input": args}), "c0brief"))
        for stdin in ("", "not json", "[]", "7", "null", '{"tool_name": 7}', '{"tool_name": null}'):
            with self.subTest(stdin=stdin):
                run(stdin)  # must not raise


if __name__ == "__main__":
    unittest.main(verbosity=1)

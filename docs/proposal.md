# A safe cancel path for AI agents

Draft, 22 November 2026. Tejaswi Suresh, RankSaga Ltd.

Today an AI agent can cancel a subscription only the way a person does: sign in with the person's password, find the cancel page, and click through screens built to tell bots from people. That is fragile, because bot defences stop agents. It is also unsafe, because an agent that holds your password can do far more than cancel. This note proposes a narrow path that works for subscribers, services and regulators, using vocabulary and conventions that already exist.

## 1. Publish where the cancel page is

The W3C's [well-known URL for changing passwords](https://w3c.github.io/webappsec-change-password-url/) lets a password manager send you straight to the right page. Cancelling needs the same signpost. Two options, both built from existing parts:

**schema.org `CancelAction`.** schema.org already defines [`CancelAction`](https://schema.org/CancelAction) and [`EntryPoint`](https://schema.org/EntryPoint). A service's help article or account page can say where cancelling happens:

```json
{
  "@context": "https://schema.org",
  "@type": "Service",
  "name": "Example Streaming, monthly plan",
  "provider": { "@type": "Organization", "name": "Example Streaming" },
  "potentialAction": {
    "@type": "CancelAction",
    "target": {
      "@type": "EntryPoint",
      "urlTemplate": "https://www.example.com/account/cancel",
      "actionPlatform": ["https://schema.org/DesktopWebPlatform", "https://schema.org/MobileWebPlatform"]
    }
  }
}
```

**A well-known URL.** `/.well-known/manage-subscriptions` would redirect to the page where a signed-in subscriber sees and cancels their plans, exactly as `/.well-known/change-password` does for passwords. It would need registration under RFC 8615.

## 2. Keep the password out of the agent's hands

Once the agent knows where to go, five rules make the cancellation safe:

1. **The person signs in, not the agent.** The agent opens the service's cancel page and hands over to the person to authenticate there, with a passkey or a one-time code. California already allows a service to require this step before an online cancellation (Cal. Bus. & Prof. Code § 17602(d)(3)). The rule keeps that step and takes the password away from the agent.
2. **A grant for one thing.** What the agent may do is limited to cancelling the named subscription. It may not buy, change plans, update payment details or accept terms.
3. **Ask before accepting any offer.** Save offers can restart a contract term or a billing cycle. The agent passes the offer to the person and does not accept it on its own.
4. **Confirmation goes to the person.** The service sends its cancellation confirmation to the subscriber's own email or app, and the agent keeps the confirmation number.
5. **The agent says who it is.** A signed agent identity (for example [Web Bot Auth](https://datatracker.ietf.org/wg/webbotauth/about/)) lets a service tell a known agent acting for a signed-in subscriber from an unknown bot, so bot defences need not block the cancellation.

## 3. What this does not change

Services keep their retention offers, as the law allows, and keep the right to authenticate. Subscribers who cancel by hand see no difference. Nothing here lets an agent cancel without the person's own sign-in.

## Related work by the author

* schema.org issue [#4984](https://github.com/schemaorg/schemaorg/issues/4984): let `EntryPoint` say which protocol it implements, for agent checkout endpoints.
* IETF Internet-Draft [draft-suresh-webbotauth-verification-outcome](https://datatracker.ietf.org/doc/draft-suresh-webbotauth-verification-outcome/): how a site reports whether it verified an agent's signature.
* [Fine Print](https://github.com/frostyhand/fine-print): an open pre-payment check that stops agents paying for subscriptions the shopper did not ask for.

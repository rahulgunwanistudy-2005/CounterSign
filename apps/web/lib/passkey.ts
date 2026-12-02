import {
  startAuthentication,
  startRegistration,
  type PublicKeyCredentialCreationOptionsJSON,
  type PublicKeyCredentialRequestOptionsJSON,
} from "@simplewebauthn/browser";

import { post, type Schema } from "./api";

/** Create a passkey if the buyer has none, then sign the cart with it. */
export async function confirmWithPasskey(token: string): Promise<void> {
  let step = await post<Schema["PasskeyStep"]>("/v1/buyer/passkey/begin", { token });
  if (step.step === "register") {
    const credential = await startRegistration({
      optionsJSON: step.options as unknown as PublicKeyCredentialCreationOptionsJSON,
    });
    await post("/v1/buyer/passkey/register", {
      token,
      body: { nonce: step.nonce, credential },
    });
    step = await post<Schema["PasskeyStep"]>("/v1/buyer/passkey/begin", { token });
  }
  const credential = await startAuthentication({
    optionsJSON: step.options as unknown as PublicKeyCredentialRequestOptionsJSON,
  });
  await post("/v1/buyer/passkey/confirm", { token, body: { nonce: step.nonce, credential } });
}

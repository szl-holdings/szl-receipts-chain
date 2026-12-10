# Space mirror: szl-receipts-chain

[Hugging Face snapshot](https://huggingface.co/spaces/SZLHOLDINGS/szl-receipts-chain/tree/0dc7539ecd2a9cc257c927dd2ba644cedc56751a) · [file digests](SPACE_LOCK.json)

This backing repository mirrors the Space at the linked revision. It does not publish to Hugging Face. The lock covers all files from that snapshot except the provider's LFS attributes. The GitHub license, tools, workflows, lock and wire records are local metadata.

The LAP148 serialization error replaced some files with a 15-byte JavaScript object marker. WIRE_MANIFEST.json is the historical import record, not the current inventory. Prior notes and any GitHub-specific card text are retained in git history at 872089144c6dd48c884fc67ea31e607ee6d41e42. The Space card is restored from the snapshot.

Run `python3 -I -B tools/check_mirror.py` to compare the committed mirror with its lock. This does not attest the running service or track a moving Hub branch. To update, review a pinned Space revision, compare the full set of Git blob bytes, and update the lock and content together.

Local preview: `docker build -t szl-receipts-chain .` then `docker run --rm -p 127.0.0.1:7860:7860 szl-receipts-chain`.

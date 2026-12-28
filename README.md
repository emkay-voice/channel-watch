# <img src='https://raw.githubusercontent.com/emkay-voice/design/main/icons/emkay.png' width='50' height='50' style='vertical-align:bottom'/> Channel watch

Television channels and radio stations move, and nobody tells us. Every night this asks all channels in
[Emkay](https://emkay.ai)'s television and radio sources whether they still send.

**[Tonight's list](REPORT.md)** · **[Channels that are away](https://github.com/emkay-voice/channel-watch/issues)**

## What it does

- It finds the sources in [Klondike](https://emkay.ai/klondike) (*TV Source Plugin* and *Radio Source Plugin*), installs them and asks them for
  their channels, as Emkay does. A new source is watched from the first night after Klondike has it.
- A channel is well when its stream answers, has something in it, and may be read by a browser. For a station's own player, its page has to answer.
- After three nights away there is an issue. It closes by itself when the channel is back.
- Channels for one country only often say no to a machine elsewhere, and GitHub's are mostly in the USA. That is shown as 🌍 and is never an issue.

## iptv-org as a tip

Many people keep [iptv-org's list](https://github.com/iptv-org/iptv) up to date, so a new address is often there before we notice. The list and the
issues say when they have another address for a channel of ours **on the sender's own domain**. It is a tip, never put in by itself: the list
also has streams from others than the sender. Look at the station's own page first, and read its terms again.

## What it doesn't do

It can't see whether the right programme is on, and it doesn't notice when a sender changes its terms. Films (Archive TV) and channels
people add themselves are not here.

## By hand

```sh
python watch.py           # asks them all, from where you are
```

It writes `state.json` and `REPORT.md`. Only the nightly run counts nights and makes issues, so don't commit those two. From Denmark it can also ask the
Danish channels.

## License

Apache-2.0. Made by [emkay-voice](https://github.com/emkay-voice), maintained by Andreas Lorensen.

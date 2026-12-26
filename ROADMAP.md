# TES Observatory roadmap

[Download 1.1.0](https://github.com/munkholt/TES-Observatory/releases/tag/v1.1.0) · [Getting started](README.md) · [Suggest an experiment](https://github.com/munkholt/TES-Observatory/issues)

## Available in 1.1.0

Record your own games of We the People 4.2.1, run AI simulations from a save, and compare the economic reports offline. You can run several simulations at once if your PC has enough resources. Sharing reports for research is [optional and off by default](RESEARCH.md).

## Save browser in 1.1.0

[Browse local saves](save_browser/README.md), choose columns, sort and filter the list. Review the selected campaign and its reload settings. For supported clean WTP saves, choose **Load game** for ordinary play or **Load and simulate** for a confirmed AI trial. The in-game Load Game dialog remains available.

## Proposal — native XML A/B testing

**Would a larger warehouse reduce the amount of goods lost to overflow over 20 turns?** The idea is to let modders answer questions like this without editing their installed XML by hand.

1. Choose a save, one supported XML setting and an outcome to measure. Review the file, record and old and new values before starting.
2. Run a pair of simulations. **A** uses the original setting. **B** changes only that setting in an isolated copy. Both start with the same save, player, profile, seed and turn limit.
3. Repeat the pairs. The report would show the difference for each pair, the average change and how much the results varied. It would flag incomplete runs. Even with the same seed, two runs can diverge.

Observatory would check which values the game actually loaded, record the exact XML change and reject settings that require a new game or conflict with the save. Experimental reports would stay local and separate from ordinary WTP research data.

This proposal has no target release or date. **Which XML setting would you try first, and what outcome would you measure?** [Share an example on GitHub](https://github.com/munkholt/TES-Observatory/issues).

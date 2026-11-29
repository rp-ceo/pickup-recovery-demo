## Browser model

The live inbox encodes each new message with [Potion Base 8M by MinishLab](https://huggingface.co/minishlab/potion-base-8M/tree/bf8b056651a2c21b8d2565580b8569da283cab23). The original model uses the MIT license. This copy contains its vocabulary and weights quantized to signed bytes with a separate scale per token. The reader averages token vectors and compares their direction with labelled pickup examples. Similarity cutoffs are heuristics. The model is intended for English.

To reproduce the weights, download `model.safetensors` and `vocab.txt` from the linked revision into one directory, then run `python pack.py DIRECTORY` from this folder.

# captions: fixed identity block, Ember writes only what changes

from `scripts/05_caption.py`

```python
IDENT = ("buddy_cat, white and tabby cat, tabby markings on head, white inverted V blaze, pink nose, yellow-green eyes, "
         "white chest, white legs, ringed tail")

PROMPT = """Write LoRA training tags for {n} photos of the same cat, each preceded by 'PHOTO <k>'.
Tags, in this order:
1. framing, one of: full body, upper body, face close-up, partial view
2. one pose tag, one of: sitting, standing, walking, lying, loaf, curled up, crouching
3. camera view and what the cat is doing
4. any gear the cat wears, named exactly with colour, for example: blue collar, red and black plaid harness, leash,
   bow tie, shirt. If the cat wears nothing, write: no collar
5. setting, background, lighting, props
Do NOT describe the cat's fur, colours, markings, eyes, nose, tail or breed. 6 to 12 short comma tags, lowercase.
Reply ONLY a JSON array: [{{"k": int, "tags": "comma, separated, tags"}}]"""
```

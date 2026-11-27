"""write the run-4 kohya configs and sample prompts from the run-3 ones, and token-check every sample prompt.
Illustrious XL v2.0 -> Buddy LoRA v0.4: dataset buddy-photo-v4 + regularization set buddy-reg-illustrious-v1, 6 epochs
(the reg set doubles steps per epoch). SDXL Base 1.0 -> Buddy LoRA v0.2: dataset buddy-photo-v4, 8 epochs."""
from common import *
from count_tokens import count, LIMIT

P = ("solo, no humans, animal focus, buddy_cat, mature cat, dark brown and black tabby and white cat, "
     "tabby markings on head, yellow-green eyes, ringed tail")
STYLE = {"illustrious-xl-v2.0": "full body, storybook illustration, best quality, amazing quality, very aesthetic, absurdres",
         "sdxl-base-1.0": "full body, photo, best quality, sharp focus"}
SCENES = [("standing on all fours", "wooden floor, living room", 1798496666), ("sitting upright", "garden path", 1798496667),
          ("walking", "forest trail, ferns", 1798496668), ("curled up", "woven rug, fireplace", 1798496669)]
bad = 0
for m, sty in STYLE.items():
    lines = []
    for pose, place, seed in SCENES:
        t = f"{P}, {pose}, {place}, {sty}"; n = count(t); bad += n >= LIMIT
        print(f"{n:3} {'OVER' if n >= LIMIT else 'ok'} {m} {pose}")
        lines.append(f"{t} --w 1024 --h 1024 --l 5.5 --s 28 --d {seed}")
    (ROOT / f"config/run4-sample-prompts-{m}.txt").write_text("\n".join(lines) + "\n")

src = (ROOT / "config/run3-illustrious-xl-v2.0.toml").read_text()
il = (src.replace('output_name = "buddy-lora-illustrious-xl-v2.0-v0.3"', 'output_name = "buddy-lora-illustrious-xl-v2.0-v0.4"')
         .replace("max_train_epochs = 8", "max_train_epochs = 6"))
il = "\n".join(l for l in il.splitlines() if not l.startswith("# dataset"))
il = ("# dataset buddy-photo-v4 (572 images, 653 per epoch) + regularization set buddy-reg-illustrious-v1 (base-model storybook cats,\n"
      "# no trigger word) so the LoRA keeps the drawn style\n" + il + '\nreg_data_dir = "/opt/buddy/reg"\nprior_loss_weight = 1.0\n')
(ROOT / "config/run4-illustrious-xl-v2.0.toml").write_text(il)
sd = (ROOT / "config/run3-sdxl-base-1.0.toml").read_text()
sd = "\n".join(l for l in sd.splitlines() if not l.startswith("# dataset"))
(ROOT / "config/run4-sdxl-base-1.0.toml").write_text("# dataset buddy-photo-v4 (572 images, 653 per epoch)\n" + sd + "\n")
raise SystemExit(1 if bad else 0)

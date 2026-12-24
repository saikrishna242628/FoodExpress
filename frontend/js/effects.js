// Play only after the server confirms the change. Feedback is optional on older browsers.
function celebrate(button, kind, amount = 1) {
  if (
    !button.isConnected ||
    !button.animate ||
    matchMedia("(prefers-reduced-motion: reduce)").matches
  )
    return;
  const box = button.getBoundingClientRect();
  const midX = box.left + box.width / 2;
  const midY = box.top + box.height / 2;
  const spring = { duration: 450, easing: "cubic-bezier(.2,.8,.25,1)" };
  button.animate(
    [
      { transform: "scale(1)" },
      { transform: "scale(.92)", offset: 0.18 },
      { transform: "scale(1.13)", offset: 0.54 },
      { transform: "scale(1)" },
    ],
    spring,
  );
  function floatParticle(node, frames, duration) {
    node.classList.add("feedback-particle");
    node.setAttribute("aria-hidden", "true");
    node.style.left = midX + "px";
    node.style.top = midY + "px";
    (button.closest("dialog") && kind === "favorite"
      ? button.closest("dialog")
      : document.body
    ).append(node);
    const animation = node.animate(frames, { duration, easing: "ease-out" });
    animation.onfinish = animation.oncancel = () => node.remove();
  }
  if (kind === "favorite") {
    for (let i = 0; i < 9; i++) {
      const angle = (i / 9) * Math.PI * 2;
      const dot = document.createElement("span");
      dot.className = "heart-spark";
      dot.style.backgroundColor = ["#e85d32", "#e93b70", "#f6ae48"][i % 3];
      const ray = (d) =>
        "translate(" +
        Math.cos(angle) * d +
        "px," +
        Math.sin(angle) * d +
        "px)";
      floatParticle(
        dot,
        [
          { transform: ray(9) + " scale(.4)", opacity: 0 },
          { transform: ray(21) + " scale(1)", opacity: 1, offset: 0.32 },
          { transform: ray(i % 2 ? 36 : 45) + " scale(.2)", opacity: 0 },
        ],
        510,
      );
    }
    return;
  }
  const cart = document.querySelector(".cart-link");
  const dest = cart.getBoundingClientRect();
  const visible = dest.bottom > 0 && dest.top < innerHeight;
  const x = visible ? dest.left + dest.width / 2 - midX : 0;
  const y = visible ? dest.top + dest.height / 2 - midY : -95;
  const badge = document.createElement("span");
  badge.className = "cart-flight";
  badge.textContent = "+" + amount;
  floatParticle(
    badge,
    [
      { transform: "translate(0,-10px) scale(.6)", opacity: 0 },
      { transform: "translate(0,-39px) scale(1.1)", opacity: 1, offset: 0.23 },
      {
        transform: "translate(" + x * 0.5 + "px," + (y * 0.55 - 40) + "px)",
        opacity: 1,
        offset: 0.6,
      },
      {
        transform: "translate(" + x + "px," + y + "px) scale(.45)",
        opacity: 0,
      },
    ],
    680,
  );
  if (visible)
    cart.animate(
      [
        { transform: "scale(1)" },
        { transform: "scale(1.16) rotate(-5deg)" },
        { transform: "scale(1)" },
      ],
      { ...spring, delay: 490 },
    );
}

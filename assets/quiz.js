// Reusable quiz component.
// Usage: <div class="quiz" data-quiz='[{"q":"...","options":["a","b"],"answer":1,"why":"..."}]'></div>
// Learner commits to an answer; feedback is immediate. Options keep the order given
// (put the correct answer in varying positions, and keep option lengths equal).
(function () {
  document.querySelectorAll(".quiz[data-quiz]").forEach(function (root) {
    var items = JSON.parse(root.dataset.quiz);
    var correct = 0, answered = 0;
    var score = document.createElement("p");
    score.className = "score";
    items.forEach(function (item, qi) {
      var box = document.createElement("div");
      box.className = "q";
      var p = document.createElement("p");
      p.textContent = (qi + 1) + ". " + item.q;
      box.appendChild(p);
      var fb = document.createElement("div");
      fb.className = "fb";
      var buttons = item.options.map(function (text, oi) {
        var b = document.createElement("button");
        b.textContent = text;
        b.addEventListener("click", function () {
          buttons.forEach(function (x) { x.disabled = true; });
          answered++;
          if (oi === item.answer) { b.classList.add("right"); correct++; fb.textContent = "Correct. " + item.why; }
          else { b.classList.add("wrong"); buttons[item.answer].classList.add("right");
                 fb.textContent = "Not quite. " + item.why; }
          if (answered === items.length) score.textContent = "Score: " + correct + " / " + items.length;
        });
        box.appendChild(b);
        return b;
      });
      box.appendChild(fb);
      root.appendChild(box);
    });
    root.appendChild(score);
  });
})();

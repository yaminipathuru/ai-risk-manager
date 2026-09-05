document.addEventListener("DOMContentLoaded", () => {
  const canvas = document.getElementById("riskChart");
  if (!canvas || typeof Chart === "undefined") return;
  const values = [
    Number(canvas.dataset.low || 0),
    Number(canvas.dataset.medium || 0),
    Number(canvas.dataset.high || 0),
    Number(canvas.dataset.critical || 0),
  ];
  new Chart(canvas, {
    type: "doughnut",
    data: {
      labels: ["LOW", "MEDIUM", "HIGH", "CRITICAL"],
      datasets: [
        {
          data: values,
          backgroundColor: ["#1f6f54", "#8a6d1f", "#c26a21", "#a12d3a"],
          borderWidth: 0,
        },
      ],
    },
    options: {
      plugins: {
        legend: { labels: { color: "#e8eefc" } },
      },
    },
  });
});

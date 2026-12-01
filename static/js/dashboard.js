document.addEventListener("DOMContentLoaded", function () {
  var cash = document.getElementById("cashFlowChart");
  if (cash && window.ledgerChartData && window.Chart) {
    new Chart(cash, {
      type: "line",
      data: { labels: window.ledgerChartData.labels, datasets: [
        { label: "Revenue", data: window.ledgerChartData.income, borderColor: "#6d9876", backgroundColor: "rgba(143,174,150,.12)", fill: true, tension: .38, borderWidth: 2, pointRadius: 2 },
        { label: "Expenses", data: window.ledgerChartData.expense, borderColor: "#d0a16c", backgroundColor: "rgba(208,161,108,.04)", fill: false, tension: .38, borderWidth: 2, pointRadius: 2 }
      ] },
      options: { maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: {
        x: { grid: { display: false }, ticks: { color: "#89938b", font: { size: 10 } } },
        y: { beginAtZero: true, grid: { color: "#eef1ed" }, ticks: { color: "#89938b", font: { size: 9 }, callback: function (v) { return Number(v).toLocaleString(); } } }
      } }
    });
  }
  var analytics = document.getElementById("analyticsChart");
  if (analytics && window.analyticsData && window.Chart) {
    new Chart(analytics, {
      type: "bar",
      data: { labels: window.analyticsData.map(function (row) { return row.month; }), datasets: [
        { label: "Revenue", data: window.analyticsData.map(function (row) { return row.income; }), backgroundColor: "#8fae96", borderRadius: 4 },
        { label: "Expenses", data: window.analyticsData.map(function (row) { return row.expense; }), backgroundColor: "#d8b183", borderRadius: 4 }
      ] },
      options: { maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: {
        x: { grid: { display: false }, ticks: { color: "#89938b", font: { size: 9 }, maxRotation: 0 } },
        y: { beginAtZero: true, grid: { color: "#eef1ed" }, ticks: { color: "#89938b", font: { size: 9 } } }
      } }
    });
  }
});

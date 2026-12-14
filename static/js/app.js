(function () {
  "use strict";

  var menuToggle = document.getElementById("menuToggle");
  var sidebar = document.getElementById("sidebar");
  if (menuToggle && sidebar) {
    menuToggle.addEventListener("click", function () {
      sidebar.classList.toggle("sidebar-open");
    });
    document.addEventListener("click", function (event) {
      if (window.innerWidth <= 900 && sidebar.classList.contains("sidebar-open") &&
          !sidebar.contains(event.target) && !menuToggle.contains(event.target)) {
        sidebar.classList.remove("sidebar-open");
      }
    });
  }

  document.querySelectorAll("form[data-confirm]").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      if (!window.confirm(form.getAttribute("data-confirm"))) {
        event.preventDefault();
      }
    });
  });

  var lines = document.getElementById("transactionLines");
  var template = document.getElementById("lineTemplate");
  var total = document.getElementById("transactionTotal");
  var addLine = document.getElementById("addLine");
  if (lines && template && total) {
    var isPurchase = lines.getAttribute("data-kind") === "purchase";

    function updateTotals() {
      var amount = 0;
      lines.querySelectorAll(".transaction-line").forEach(function (line) {
        var select = line.querySelector(".medicine-select");
        var option = select.options[select.selectedIndex];
        var quantity = parseInt(line.querySelector(".quantity-input").value, 10) || 0;
        var price = isPurchase
          ? (parseFloat(line.querySelector(".price-input").value) || 0)
          : (option && option.dataset.price ? parseFloat(option.dataset.price) : 0);
        amount += quantity * price;
        var priceLabel = line.querySelector(".line-price");
        if (priceLabel) priceLabel.textContent = price.toFixed(2);
      });
      total.textContent = "$" + amount.toFixed(2);
    }

    function bindLine(line) {
      var select = line.querySelector(".medicine-select");
      select.addEventListener("change", function () {
        if (isPurchase) {
          var option = select.options[select.selectedIndex];
          line.querySelector(".price-input").value = option && option.dataset.price ? option.dataset.price : "0.00";
        }
        updateTotals();
      });
      line.querySelector(".quantity-input").addEventListener("input", updateTotals);
      var priceInput = line.querySelector(".price-input");
      if (priceInput) priceInput.addEventListener("input", updateTotals);
      line.querySelector(".remove-line").addEventListener("click", function () {
        if (lines.querySelectorAll(".transaction-line").length > 1) {
          line.remove();
          updateTotals();
        }
      });
    }

    lines.querySelectorAll(".transaction-line").forEach(bindLine);
    if (addLine) {
      addLine.addEventListener("click", function () {
        var fragment = template.content.cloneNode(true);
        var line = fragment.querySelector(".transaction-line");
        lines.appendChild(fragment);
        bindLine(line);
      });
    }
    updateTotals();
  }

  function renderSalesChart() {
    var chartCanvas = document.getElementById("salesChart");
    if (!chartCanvas || !window.Chart || !window.mediStockChart) return;
    var context = chartCanvas.getContext("2d");
    var gradient = context.createLinearGradient(0, 0, 0, 280);
    gradient.addColorStop(0, "rgba(45, 114, 232, .20)");
    gradient.addColorStop(1, "rgba(45, 114, 232, 0)");
    new Chart(context, {
      type: "line",
      data: {
        labels: window.mediStockChart.labels,
        datasets: [{
          data: window.mediStockChart.values,
          borderColor: "#3275e8",
          backgroundColor: gradient,
          borderWidth: 3,
          pointRadius: 3,
          pointHoverRadius: 5,
          pointBackgroundColor: "#fff",
          pointBorderColor: "#3275e8",
          pointBorderWidth: 2,
          fill: true,
          tension: 0.38
        }]
      },
      options: {
        maintainAspectRatio: false,
        plugins: { legend: { display: false }, tooltip: { displayColors: false, callbacks: {
          label: function (item) { return " $" + Number(item.raw).toFixed(2); }
        }}},
        scales: {
          x: { grid: { display: false }, border: { display: false }, ticks: { color: "#8995a8" } },
          y: { beginAtZero: true, grid: { color: "#edf1f6" }, border: { display: false },
            ticks: { color: "#8995a8", callback: function (value) { return "$" + value; } } }
        }
      }
    });
  }
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", renderSalesChart);
  } else {
    renderSalesChart();
  }
})();

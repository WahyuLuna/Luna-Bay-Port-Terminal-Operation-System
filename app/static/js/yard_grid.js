/**
 * Luna Bay TOS - Yard Grid Interactive Visualization
 * Renders yard block grids with color-coded container cells.
 */

document.addEventListener('DOMContentLoaded', function() {
    // Enhance grid cells with click navigation
    const gridCells = document.querySelectorAll('.grid-cell[data-container-id]');
    gridCells.forEach(function(cell) {
        cell.style.cursor = 'pointer';
        cell.addEventListener('click', function() {
            const containerId = this.dataset.containerId;
            if (containerId) {
                window.location.href = '/containers/' + containerId;
            }
        });
    });

    // Tier toggle (collapse/expand)
    const tierLabels = document.querySelectorAll('.tier-label');
    tierLabels.forEach(function(label) {
        label.style.cursor = 'pointer';
        label.title = 'Klik untuk sembunyikan/tampilkan';
        label.addEventListener('click', function() {
            const container = this.nextElementSibling;
            if (container && container.classList.contains('yard-grid-container')) {
                if (container.style.display === 'none') {
                    container.style.display = '';
                    this.style.opacity = '1';
                } else {
                    container.style.display = 'none';
                    this.style.opacity = '0.5';
                }
            }
        });
    });

    // Block card occupancy animation on overview page
    const occupancyFills = document.querySelectorAll('.occupancy-fill');
    if (occupancyFills.length > 0) {
        const observer = new IntersectionObserver(function(entries) {
            entries.forEach(function(entry) {
                if (entry.isIntersecting) {
                    const fill = entry.target;
                    const width = fill.style.width;
                    fill.style.width = '0%';
                    requestAnimationFrame(function() {
                        fill.style.transition = 'width 0.6s ease';
                        fill.style.width = width;
                    });
                    observer.unobserve(fill);
                }
            });
        }, { threshold: 0.1 });

        occupancyFills.forEach(function(fill) {
            observer.observe(fill);
        });
    }
});

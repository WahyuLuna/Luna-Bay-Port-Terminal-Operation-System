from flask import Blueprint, render_template, redirect, url_for, flash
from flask_login import login_required
from app.services.auth_service import role_required
from app.data_manager.yard_data import YardData
from app.data_manager.container_data import ContainerData

yard_bp = Blueprint('yard', __name__)


@yard_bp.route('/yard')
@login_required
@role_required(['SA', 'DE', 'DA', 'DR'])
def overview():
    blocks = YardData.get_all_blocks()
    overall_occupancy = YardData.get_occupancy_ratio()

    total_occupied = sum(b.occupied_count for b in blocks)
    total_capacity = sum(b.max_capacity_teu for b in blocks)

    return render_template('yard/overview.html',
                           blocks=blocks,
                           overall_occupancy=overall_occupancy,
                           total_occupied=total_occupied,
                           total_capacity=total_capacity)


@yard_bp.route('/yard/<block_code>')
@login_required
@role_required(['SA', 'DE', 'DA', 'DR'])
def block_detail(block_code):
    block = YardData.get_block_by_code(block_code)
    if not block:
        flash('Blok tidak ditemukan.', 'danger')
        return redirect(url_for('yard.overview'))

    grid = YardData.get_block_grid(block.id)
    containers_in_block = ContainerData.get_by_block(block_code)

    return render_template('yard/block_detail.html',
                           block=block,
                           grid=grid,
                           containers_in_block=containers_in_block)

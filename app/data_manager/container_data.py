from app.models.container import Container
from app.data_manager.base import BaseDataManager


class ContainerData(BaseDataManager):

    @staticmethod
    def get_all(page=1, per_page=20, status=None, container_type=None, size=None, iso=None):
        query = Container.query
        if status:
            query = query.filter_by(status=status)
        if container_type:
            query = query.filter_by(container_type=container_type)
        if size:
            query = query.filter_by(size=size)
        if iso:
            query = query.filter(Container.iso_code.ilike(f'%{iso}%'))
        query = query.order_by(Container.created_at.desc())
        return ContainerData.paginate(query, page, per_page)

    @staticmethod
    def get_by_id(container_id):
        return Container.query.get(container_id)

    @staticmethod
    def get_by_iso(iso_code):
        return Container.query.filter_by(iso_code=iso_code).first()

    @staticmethod
    def get_active_count():
        return Container.query.filter(
            Container.status.in_(['GI', 'IY', 'LD', 'DC', 'YM'])
        ).count()

    @staticmethod
    def get_count_by_status():
        from sqlalchemy import func
        results = Container.query.with_entities(
            Container.status, func.count(Container.id)
        ).group_by(Container.status).all()
        return {status: count for status, count in results}

    @staticmethod
    def get_active(limit=200):
        """Return kontainer aktif (belum Gate Out) dengan batas jumlah untuk dropdown."""
        return Container.query.filter(
            Container.status.in_(['GI', 'IY', 'LD', 'DC', 'YM'])
        ).order_by(Container.iso_code).limit(limit).all()

    @staticmethod
    def search(keyword):
        return Container.query.filter(
            Container.iso_code.ilike(f'%{keyword}%') |
            Container.shipper.ilike(f'%{keyword}%') |
            Container.consignee.ilike(f'%{keyword}%')
        ).all()

    @staticmethod
    def get_by_status(status):
        """Get all containers with a specific status."""
        return Container.query.filter_by(status=status).order_by(
            Container.iso_code
        ).all()

    @staticmethod
    def get_by_block(block_code):
        """Get all containers currently in a specific block."""
        return Container.query.filter(
            Container.current_block == block_code,
            Container.status.in_(['GI', 'IY', 'LD', 'DC', 'YM'])
        ).order_by(Container.current_slot, Container.current_row).all()

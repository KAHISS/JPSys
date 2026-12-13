from decimal import Decimal

from django.db import models, transaction
from django.contrib.auth import get_user_model
from apps.inventory.models import Product

User = get_user_model()


class OrderSale(models.Model):
    class Meta:
        verbose_name = "Pedido de Venda"
        verbose_name_plural = "Pedidos de Venda"
        ordering = ['-created_at']

    class Status(models.TextChoices):
        PENDING = "pending", "Pendente",
        PAID = "paid", "Pago",
        CANCELED = "canceled", "Cancelado"

    class PaymentMethod(models.TextChoices):
        PIX = "pix", "Pix"
        CREDIT_CARD = "credit_card", "Cartão de Crédito"
        DEBIT_CARD = "debit_card", "Cartão de Débito"
        CASH = "cash", "Dinheiro"

    client = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        related_name='orders_sales',
        verbose_name="Cliente",
        null=True
    )
    status = models.CharField("Status", max_length=10,
                              choices=Status.choices, default='pending')
    payment_method = models.CharField(
        "Método de Pagamento",
        max_length=20,
        choices=PaymentMethod.choices,
        default='pix'
    )
    observations = models.TextField(
        blank=True, null=True, verbose_name="Observações")
    total_quantity = models.PositiveIntegerField(
        "Quantidade total de itens", default=1)
    total_value = models.DecimalField(
        "Value total", max_digits=10, decimal_places=2, default=0.00)
    created_at = models.DateTimeField("Criado em", auto_now_add=True)
    updated_at = models.DateTimeField("Atualizado em", auto_now=True)
    return_at = models.DateField(
        "Data de Retorno", blank=True, null=True, default=None)

    def __str__(self):
        if self.client is None:
            return f"Pedido #{self.id} - Cliente removido"
        return f"Pedido #{self.id} - {self.client.get_full_name() or self.client.username}"

    def cancel(self):
        """Cancela o pedido e devolve ao estoque central as quantidades dos itens."""
        if self.status == self.Status.CANCELED:
            return False

        with transaction.atomic():
            for item in self.items.all():
                Product.objects.filter(pk=item.product_id).update(
                    stock_quantity=models.F('stock_quantity') + item.quantity
                )
            self.status = self.Status.CANCELED
            self.save()
        return True

    def save(self, *args, **kwargs):
        # Verifica se o pedido está sendo criado agora (não tem ID ainda)
        is_new = self.pk is None

        # Salva o pedido primeiro
        super().save(*args, **kwargs)

        # Só recalculamos os totais se o pedido NÃO for novo.
        # Se for novo, confiamos nos totais que já vieram preenchidos no objects.create()
        # do carrinho, porque os OrderItems só serão criados depois via bulk_create.
        if not is_new:
            dados_itens = self.items.aggregate(
                total_qtd=models.Sum('quantity'),
                total_value=models.Sum(
                    models.F('quantity') * models.F('unit_price'))
            )

            # Se a query vier vazia, o get() retorna None. O "or 0" converte para zero
            # e impede o erro de "null value" no banco de dados.
            new_qtd = dados_itens.get('total_qtd') or 0
            new_value = dados_itens.get('total_value') or Decimal('0.00')

            if self.total_quantity != new_qtd or self.total_value != new_value:
                self.total_quantity = new_qtd
                self.total_value = new_value
                super().save(update_fields=['total_quantity', 'total_value'])


class OrderItem(models.Model):
    class Meta:
        verbose_name = "Item do Pedido"
        verbose_name_plural = "Itens do Pedido"

    order = models.ForeignKey(
        OrderSale, on_delete=models.CASCADE, related_name='items', verbose_name="Pedido")
    product = models.ForeignKey(
        Product, on_delete=models.PROTECT, related_name="order_items", verbose_name="Produto")
    quantity = models.PositiveIntegerField("Quantidade", default=1)
    unit_price = models.DecimalField(
        "Preço Unitário", max_digits=10, decimal_places=2, default=0.00)

    def __str__(self):
        return f"{self.quantity}x {self.product.description} (Pedido #{self.order.id})"

    @property
    def subtotal(self):
        return self.quantity * self.unit_price

    def save(self, *args, **kwargs):
        """Salva o item ajustando o estoque central pela diferença de quantidade.

        Lança ValueError se a quantidade for inválida ou se não houver estoque
        suficiente; nesse caso nada é gravado.
        """
        if self.quantity is None or self.quantity < 1:
            raise ValueError("A quantidade deve ser maior que zero.")

        with transaction.atomic():
            if self.pk is None:
                old_quantity = 0
            else:
                old_quantity = OrderItem.objects.select_for_update().get(
                    pk=self.pk).quantity

            difference = self.quantity - old_quantity

            if difference:
                product = Product.objects.select_for_update().get(
                    pk=self.product_id)
                if difference > product.stock_quantity:
                    raise ValueError(
                        f'Estoque insuficiente para "{product.description}". '
                        f'Disponível: {product.stock_quantity}')
                Product.objects.filter(pk=product.pk).update(
                    stock_quantity=models.F('stock_quantity') - difference
                )

            super().save(*args, **kwargs)
            self.order.save()

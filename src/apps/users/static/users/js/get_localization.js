// Preenche o formulário de endereço a partir da localização do navegador.
// Só roda quando o usuário clica no botão "Usar minha localização".
function fillAddressFromLocation(button) {
  const form = button.closest("form");
  const status = form.querySelector("[data-location-status]");

  const setStatus = (text) => {
    if (status) status.textContent = text;
  };

  if (!navigator.geolocation) {
    setStatus("Seu navegador não permite obter a localização.");
    return;
  }

  button.disabled = true;
  setStatus("Buscando sua localização...");

  navigator.geolocation.getCurrentPosition(
    async function (position) {
      const { latitude, longitude } = position.coords;

      try {
        const url = `https://nominatim.openstreetmap.org/reverse?format=jsonv2&lat=${latitude}&lon=${longitude}`;
        const response = await fetch(url);
        const data = await response.json();
        const address = data.address || {};

        const values = {
          address: address.road || "",
          number: address.house_number || "",
          neighborhood: address.neighbourhood || address.suburb || "",
          cep: (address.postcode || "").replace(/\D/g, "").slice(0, 8),
          city: address.city || address.town || address.village || "",
        };

        Object.entries(values).forEach(([name, value]) => {
          const input = form.querySelector(`[name="${name}"]`);
          if (input && value) input.value = value;
        });

        setStatus("Endereço preenchido. Confira os dados antes de salvar.");
      } catch (error) {
        setStatus("Não foi possível buscar o endereço. Preencha manualmente.");
      } finally {
        button.disabled = false;
      }
    },
    function (error) {
      const messages = {
        [error.PERMISSION_DENIED]: "Permissão de localização negada.",
        [error.POSITION_UNAVAILABLE]: "Localização indisponível.",
        [error.TIMEOUT]: "Tempo esgotado ao obter a localização.",
      };
      setStatus(messages[error.code] || "Erro ao obter a localização.");
      button.disabled = false;
    },
    { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 }
  );
}

from pathlib import Path
import re

main = Path("lib/main.dart")
s = main.read_text()
s = s.replace(
    "import 'package:shared_preferences/shared_preferences.dart';",
    "import 'package:shared_preferences/shared_preferences.dart';\nimport 'package:flutter_contacts/flutter_contacts.dart';"
)
s = s.replace(r";\n              final c", ";\n              final c")
s = s.replace("VoidCallback changed) => Padding(", "[VoidCallback? changed]) => Padding(")
s = s.replace("onChanged: (_) => changed()));", "onChanged: (_) => changed?.call()));")

if "void deleteCustomer(String customerId)" not in s:
    s = s.replace(
        "  void pay(Debt debt, double amount) {\n    debt.paid = (debt.paid + amount).clamp(0, debt.amount).toDouble();\n    save();\n  }",
        "  void pay(Debt debt, double amount) {\n    debt.paid = (debt.paid + amount).clamp(0, debt.amount).toDouble();\n    save();\n  }\n\n  void deleteCustomer(String customerId) {\n    customers.removeWhere((c) => c.id == customerId);\n    debts.removeWhere((d) => d.customerId == customerId);\n    save();\n  }"
    )

customers_page = r'''
class CustomersPage extends StatelessWidget {
  const CustomersPage({super.key, required this.store});
  final AppStore store;
  @override
  Widget build(BuildContext context) => store.customers.isEmpty
    ? const Center(child: Text('Nenhum cliente cadastrado. Toque em Cliente para começar.'))
    : ListView(padding: const EdgeInsets.all(12), children: store.customers.map((c) {
      final balance = store.debts.where((d) => d.customerId == c.id).fold(0.0, (s, d) => s + d.balance);
      return Card(color: Colors.white, child: ListTile(
        leading: const CircleAvatar(child: Icon(Icons.person)),
        title: Text(c.name),
        subtitle: Text('${c.phone.isEmpty ? "Sem WhatsApp cadastrado" : c.phone} - Saldo em aberto: ${money.format(balance)}'),
        isThreeLine: true,
        trailing: Row(mainAxisSize: MainAxisSize.min, children: [
          Text(money.format(balance), style: const TextStyle(fontWeight: FontWeight.w600)),
          IconButton(
            tooltip: 'Excluir cliente',
            icon: const Icon(Icons.delete_forever_outlined, color: Colors.red),
            onPressed: () => _confirmDeleteCustomer(context, store, c, balance),
          ),
        ]),
        onTap: () => showDialog(context: context, builder: (_) => AlertDialog(
          title: Text(c.name),
          content: Text('WhatsApp / telefone: ${c.phone.isEmpty ? "Não cadastrado" : c.phone} - Saldo em aberto: ${money.format(balance)}'),
          actions: [
            TextButton(onPressed: () => Navigator.pop(context), child: const Text('Fechar')),
            TextButton.icon(
              onPressed: () { Navigator.pop(context); _confirmDeleteCustomer(context, store, c, balance); },
              icon: const Icon(Icons.delete_outline, color: Colors.red),
              label: const Text('Excluir', style: TextStyle(color: Colors.red)),
            ),
          ],
        )),
      ));
    }).toList());
}

Future<void> _confirmDeleteCustomer(BuildContext context, AppStore store, Customer customer, double balance) async {
  final linkedDebts = store.debts.where((d) => d.customerId == customer.id).length;
  final ok = await showDialog<bool>(context: context, builder: (dialogContext) => AlertDialog(
    title: const Text('Excluir cliente?'),
    content: Text('Deseja excluir ${customer.name}? Esta ação também apagará ${linkedDebts} fiado(s) vinculado(s), incluindo o saldo de ${money.format(balance)}. Não será possível desfazer.'),
    actions: [
      TextButton(onPressed: () => Navigator.pop(dialogContext, false), child: const Text('Cancelar')),
      FilledButton.tonal(
        style: FilledButton.styleFrom(foregroundColor: Colors.red),
        onPressed: () => Navigator.pop(dialogContext, true),
        child: const Text('Excluir tudo'),
      ),
    ],
  ));
  if (ok == true) {
    store.deleteCustomer(customer.id);
    if (context.mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Cliente e fiados vinculados excluídos.')));
  }
}
'''
s, count = re.subn(r'class CustomersPage extends StatelessWidget \{.*?(?=\nclass DebtsPage extends StatelessWidget \{)', customers_page, s, count=1, flags=re.S)
if count != 1:
    raise SystemExit("Não foi possível atualizar a tela de clientes.")

add_customer = r'''
Future<void> _addCustomer(BuildContext context, AppStore store) async {
  final name = TextEditingController();
  final phone = TextEditingController();

  Future<void> chooseContact(BuildContext dialogContext, StateSetter setDialogState) async {
    try {
      // Abre o seletor nativo do Android/iOS, em vez de tentar listar os contatos
      // dentro do aplicativo. O próprio sistema apresenta a agenda ao usuário.
      final Contact? selected = await FlutterContacts.openExternalPick();
      if (!dialogContext.mounted || selected == null) return;

      // Alguns aparelhos retornam apenas o registro básico; recarrega os campos
      // para garantir nome e telefones antes de preencher o cadastro.
      final Contact? fullContact = await FlutterContacts.getContact(selected.id);
      final contact = fullContact ?? selected;
      if (contact.phones.isEmpty) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Esse contato não tem telefone cadastrado. Escolha outro contato.')));
        return;
      }
      setDialogState(() {
        name.text = contact.displayName;
        phone.text = contact.phones.first.number;
      });
    } catch (error) {
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Não foi possível abrir os contatos do celular: $error')));
      }
    }
  }

  final ok = await showDialog<bool>(context: context, builder: (dialogContext) => StatefulBuilder(builder: (dialogContext, setDialogState) => AlertDialog(
    title: const Text('Novo cliente'),
    content: Column(mainAxisSize: MainAxisSize.min, children: [
      TextField(controller: name, decoration: const InputDecoration(labelText: 'Nome do cliente')),
      TextField(
        controller: phone,
        keyboardType: TextInputType.phone,
        decoration: InputDecoration(
          labelText: 'WhatsApp / telefone',
          suffixIcon: IconButton(
            tooltip: 'Buscar nos contatos',
            onPressed: () => chooseContact(dialogContext, setDialogState),
            icon: const Icon(Icons.contacts_outlined),
          ),
        ),
      ),
      const SizedBox(height: 6),
      Align(alignment: Alignment.centerRight, child: TextButton.icon(
        onPressed: () => chooseContact(dialogContext, setDialogState),
        icon: const Icon(Icons.contact_phone_outlined),
        label: const Text('Buscar nos contatos salvos'),
      )),
    ]),
    actions: [
      TextButton(onPressed: () => Navigator.pop(dialogContext, false), child: const Text('Cancelar')),
      FilledButton(onPressed: () => Navigator.pop(dialogContext, true), child: const Text('Salvar')),
    ],
  )));
  if (ok == true && name.text.trim().isNotEmpty) store.addCustomer(name.text.trim(), phone.text.trim());
  name.dispose();
  phone.dispose();
}
'''
s, count = re.subn(r'Future<void> _addCustomer\(BuildContext context, AppStore store\) async \{.*?(?=\nFuture<void> _addDebt\()', add_customer, s, count=1, flags=re.S)
if count != 1:
    raise SystemExit("Não foi possível atualizar o cadastro de clientes.")
main.write_text(s)

pubspec = Path("pubspec.yaml")
p = pubspec.read_text()
if "flutter_contacts:" not in p:
    p = p.replace("  shared_preferences: ^2.2.3", "  shared_preferences: ^2.2.3\n  flutter_contacts: ^1.1.9+2")
pubspec.write_text(p)
print("Tela de clientes e seleção de contatos atualizadas.")
